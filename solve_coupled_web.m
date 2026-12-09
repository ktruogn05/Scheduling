function result = solve_coupled_web(config)
% solve_coupled.m
% Xếp lịch hội đồng bảo vệ luận văn — Mô hình LIÊN KẾT (1.54)
% laplich(v4).pdf — Giải đồng thời BT1 + BT2
% Đọc trực tiếp từ .xlsx, giải bằng intlinprog (Optimization Toolbox)

if nargin < 1 || isempty(config), config = struct(); end
runTimer = tic;
result = struct('status', 'not_started', 'message', '', 'exitflag', NaN, ...
    'objective', NaN, 'elapsed_seconds', NaN, 'output_file', '', ...
    'nP', 0, 'nD', 0, 'nK', 0, 'nS', 0, 'nVars', 0);

fprintf('============================================\n');
fprintf('  XẾP LỊCH HỘI ĐỒNG BẢO VỆ LUẬN VĂN\n');
fprintf('  Mô hình LIÊN KẾT (1.55) — intlinprog\n');
fprintf('============================================\n\n');

%% ==================== 1. CONFIG ====================
SCHEDULE_FILE = cfg(config, 'schedule_file', 'Danh sách lịch trống của giảng viên.xlsx');
DEGREE_FILE   = cfg(config, 'degree_file', 'Danh sách học vị giảng viên.xlsx');
REVIEWER_FILE = cfg(config, 'reviewer_file', 'Ma trận phản biện hội đồng.xlsx');
STUDENT_FILE  = cfg(config, 'student_file', 'Danh sách quan hệ giảng viên sinh viên.xlsx');
OUTPUT_FILE   = cfg(config, 'output_file', 'KetQua_LienKet.xlsx');
STUDENT_SHEET = cfg(config, 'student_sheet', 'HTTT');
SCHEDULE_SHEET = cfg(config, 'schedule_sheet', 'lịch trống');
M_pen = cfg(config, 'day_penalty', 10);
maxTime = cfg(config, 'max_time', 3600);
nJ = 2;

inputFiles = {SCHEDULE_FILE, DEGREE_FILE, REVIEWER_FILE, STUDENT_FILE};
for t = 1:numel(inputFiles)
    if ~isfile(inputFiles{t})
        error('solve_coupled:MissingFile', 'Không tìm thấy file: %s', inputFiles{t});
    end
end

% Kích thước được suy ra từ định dạng Excel hiện tại:
% degree: header 1 dòng; reviewer: 2 cột thông tin + nK cột;
% schedule: 2 dòng header, 2 cột thông tin + 2*nD cột;
% student: header 1 dòng, cột A đánh dấu bản ghi sinh viên.
deg_raw = readcell(DEGREE_FILE);
avail_raw = readcell(SCHEDULE_FILE, 'Sheet', SCHEDULE_SHEET);
rev_raw = readcell(REVIEWER_FILE);
stu_raw = readcell(STUDENT_FILE, 'Sheet', STUDENT_SHEET);
nP = size(deg_raw, 1) - 1;
nK = size(rev_raw, 2) - 2;
if isfield(config, 'n_days')
    nD = double(config.n_days);
else
    nD = (size(avail_raw, 2) - 2) / nJ;
end
validStudents = false(max(size(stu_raw, 1)-1, 0), 1);
for row = 2:size(stu_raw, 1)
    validStudents(row-1) = ~blank_cell(stu_raw{row, 1});
end
nS = sum(validStudents);
if nP < 1 || nK < 1 || nS < 1 || nD < 1 || nD ~= floor(nD) || ...
        size(avail_raw, 2) < 2 + nJ*nD || size(avail_raw, 1) < nP + 2
    error('solve_coupled:InvalidDimensions', ...
        'Không xác định được kích thước. Kiểm tra định dạng Excel hoặc config.n_days.');
end
if isfield(config, 'days_arr')
    days_arr = double(config.days_arr(:)');
elseif nD == 9
    days_arr = [3 4 5 7 8 9 10 11 12]; % Tương thích bộ dữ liệu cũ
else
    error('solve_coupled:MissingDays', ...
        'Cần truyền config.days_arr (chỉ số ngày thực tế) cho dữ liệu mới.');
end
if numel(days_arr) ~= nD || any(~isfinite(days_arr)) || ...
        any(diff(days_arr) <= 0) || any(days_arr < 1)
    error('solve_coupled:InvalidDays', 'config.days_arr phải tăng dần và có nD phần tử dương.');
end
result.nP = nP; result.nD = nD; result.nK = nK; result.nS = nS;

%% ==================== 2. ĐỌC DỮ LIỆU ====================
fprintf('--- Đọc dữ liệu ---\n');

% --- 2.1 Học vị & mã nhân sự ---
lect_names = strings(nP, 1);
lect_codes = strings(nP, 1);
q_p = zeros(nP, 1);

for p = 1:nP
    lect_codes(p) = strtrim(string(deg_raw{p+1, 1}));
    lect_names(p) = strtrim(string(deg_raw{p+1, 2}));
    val = deg_raw{p+1, 3};
    token = strtrim(string(val));
    if isscalar(token) && ~ismissing(token) && any(token == ["0", "1"])
        q_p(p) = str2double(token);
    else
        error('solve_coupled:Degree', 'Học vị dòng %d phải là 0 hoặc 1.', p+1);
    end
end
fprintf('  GV: %d (TS+: %d, ThS: %d)\n', nP, sum(q_p == 1), sum(q_p == 0));

% --- 2.2 Lịch trống ---
a_pij = zeros(nP, nD, nJ);
schedule_codes = strtrim(string(avail_raw(3:end, 1)));
schedule_rows = zeros(nP, 1);
for p = 1:nP
    matches = find(schedule_codes == lect_codes(p));
    if numel(matches) ~= 1
        error('solve_coupled:ScheduleCodes', ...
            'Lịch phải có đúng một dòng cho mã giảng viên %s.', lect_codes(p));
    end
    schedule_rows(p) = matches + 2;
end

for p = 1:nP
    r = schedule_rows(p);
    for d = 1:nD
        for j = 1:nJ
            c = 2 + (d-1)*2 + j;
            if r > size(avail_raw, 1) || c > size(avail_raw, 2)
                continue;
            end
            val = avail_raw{r, c};
            if isnumeric(val) && ~isnan(val) && val == 1
                a_pij(p, d, j) = 1;
            elseif (ischar(val) || isstring(val)) && any(strcmpi(strtrim(string(val)), ["x", "1"]))
                a_pij(p, d, j) = 1;
            end
        end
    end
end
fprintf('  Lịch trống: %d / %d\n', sum(a_pij(:)), nP * nD * nJ);

% --- 2.3 Ma trận phản biện ---
f_pk = zeros(nP, nK);

for row = 2:size(rev_raw, 1)
    code = strtrim(string(rev_raw{row, 1}));
    p_idx = find(lect_codes == code, 1);
    if isempty(p_idx)
        continue;
    end
    for k = 1:nK
        val = rev_raw{row, k+2};
        if isnumeric(val) && ~isnan(val) && val == 1
            f_pk(p_idx, k) = 1;
        end
    end
end

for k = 1:nK
    cnt = sum(f_pk(:, k));
    if cnt ~= 1
        fprintf('  CẢNH BÁO: HĐ %d có %d phản biện\n', k, cnt);
    end
end

% --- 2.4 Quan hệ GV - SV ---
r_s = zeros(nS, 1);
g_s = zeros(nS, 1);
sv_names = strings(nS, 1);
sv_codes = strings(nS, 1);

sc = 0;
for row = 2:size(stu_raw, 1)
    if blank_cell(stu_raw{row, 1})
        continue;
    end
    sc = sc + 1;
    if sc > nS
        break;
    end
    if size(stu_raw, 2) >= 2 && ~all(ismissing(stu_raw{row, 2}))
        sv_codes(sc) = strtrim(string(stu_raw{row, 2}));
    end
    if size(stu_raw, 2) >= 3 && ~all(ismissing(stu_raw{row, 3}))
        sv_names(sc) = strtrim(string(stu_raw{row, 3}));
    end
    if size(stu_raw, 2) >= 4 && ~all(ismissing(stu_raw{row, 4}))
        g_s(sc) = find_lect(strtrim(string(stu_raw{row, 4})), lect_names);
    end
    if size(stu_raw, 2) >= 5 && ~all(ismissing(stu_raw{row, 5}))
        r_s(sc) = find_lect(strtrim(string(stu_raw{row, 5})), lect_names);
    end
end
if sc ~= nS
    error('solve_coupled:StudentCount', 'Số sinh viên đọc được không khớp.');
end
fprintf('  SV: %d, GVHD ngoài danh sách: %d\n', sc, sum(g_s == 0));

% Kiểm tra bắt buộc trước khi xây dựng mô hình.
if any(lect_codes == "") || numel(unique(lect_codes)) ~= nP
    error('solve_coupled:LecturerCodes', 'Mã giảng viên trống hoặc trùng.');
end
if any(~ismember(q_p, [0 1]))
    error('solve_coupled:Degree', 'Cột học vị phải chứa 0 hoặc 1.');
end
if any(sum(f_pk, 1) ~= 1)
    error('solve_coupled:Reviewers', 'Mỗi hội đồng phải có đúng một phản biện hợp lệ.');
end
if any(r_s == 0)
    error('solve_coupled:StudentReviewer', ...
        'Có %d sinh viên không khớp phản biện trong danh sách giảng viên.', sum(r_s == 0));
end
if any(sv_codes == "") || numel(unique(sv_codes)) ~= nS
    error('solve_coupled:StudentCodes', 'Mã sinh viên trống hoặc trùng.');
end
if nS < 5*nK || nS > 6*nK
    error('solve_coupled:Capacity', 'Tổng sinh viên không phù hợp giới hạn 5-6 SV/hội đồng.');
end
% GVHD ngoài danh sách được phép bằng 0 như mô hình gốc.
% Lịch trống chưa nhận diện được phải được xử lý trước khi chạy solver.
if cfg(config, 'strict_availability', true)
    for pp = 1:nP
        for dd = 1:nD
            for jj = 1:nJ
                rr = schedule_rows(pp); cc = 2 + (dd-1)*2 + jj;
                v = avail_raw{rr, cc};
                if ~(isnumeric(v) && isscalar(v) && isfinite(v) && ismember(v,[0 1])) && ...
                        ~((ischar(v) || isstring(v)) && ...
                          any(strcmpi(strtrim(string(v)), ["x", "0", "1"])))
                    error('solve_coupled:UnknownAvailability', ...
                        'Lịch GV %d, ngày %d, buổi %d chưa có trạng thái rõ ràng.', pp, dd, jj);
                end
            end
        end
    end
end

% f_{r_s, k} : SV s có phản biện trùng PB HĐ k
fr_sk = zeros(nS, nK);
for s = 1:nS
    if r_s(s) >= 1
        fr_sk(s, :) = f_pk(r_s(s), :);
    end
end

%% ==================== 3. CHI PHÍ c_pij (1.15) ====================
fprintf('--- Tính chi phí ---\n');

tau = zeros(nD, nJ);
for i = 1:nD
    for j = 1:nJ
        tau(i, j) = 2 * (days_arr(i) - 1) + j;
    end
end

c_pij = zeros(nP, nD, nJ);
for p = 1:nP
    busy = [];
    for i = 1:nD
        for j = 1:nJ
            if a_pij(p, i, j) == 0
                busy = [busy; i j]; %#ok<AGROW>
            end
        end
    end
    if isempty(busy)
        continue;
    end
    for i = 1:nD
        for j = 1:nJ
            if a_pij(p, i, j) == 0
                continue;
            end
            mc = inf;
            for b = 1:size(busy, 1)
                cost = M_pen * abs(days_arr(i) - days_arr(busy(b, 1))) + ...
                       abs(tau(i, j) - tau(busy(b, 1), busy(b, 2)));
                if cost < mc
                    mc = cost;
                end
            end
            c_pij(p, i, j) = mc;
        end
    end
end

%% ==================== 4. BIẾN & BOUNDS ====================
fprintf('--- Thiết lập biến ---\n');

nDJK = nD * nJ * nK;      % 522
nY = nP * nDJK;           % 28188
nZ = nS * nK;             % 4959
nVars = nDJK + 2 * nY + nZ; % 61857

% Offsets
oX = 0;
oYC = nDJK;
oYS = nDJK + nY;
oZ = nDJK + 2 * nY;

intcon = 1:nVars;
lb = zeros(nVars, 1);
ub = ones(nVars, 1);

% --- Upper bounds thay ràng buộc (1.26)(1.27)(1.29) ---
for p = 1:nP
    for i = 1:nD
        for j = 1:nJ
            base = (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK;
            rng = base + (1:nK);
            if a_pij(p, i, j) == 0
                ub(oYC + rng) = 0; % (1.26)
                ub(oYS + rng) = 0; % (1.27)
            end
            if q_p(p) == 0
                ub(oYC + rng) = 0; % (1.29)
            end
        end
    end
end

% --- (1.28) PB phải rảnh → x = 0 ---
for k = 1:nK
    pb = find(f_pk(:, k) == 1, 1);
    if isempty(pb)
        continue;
    end
    for i = 1:nD
        for j = 1:nJ
            if a_pij(pb, i, j) == 0
                ub(oX + (i - 1) * nJ * nK + (j - 1) * nK + k) = 0;
            end
        end
    end
end

% --- (1.52) fr_sk = 0 → z = 0 ---
for s = 1:nS
    for k = 1:nK
        if fr_sk(s, k) == 0
            ub(oZ + (s - 1) * nK + k) = 0;
        end
    end
end

act = sum(ub > 0);
result.nVars = nVars;
fprintf('  Biến: %d (active: %d, fixed: %d)\n', nVars, act, nVars - act);

%% ==================== 5. HÀM MỤC TIÊU (1.54) ====================
f_obj = zeros(nVars, 1);

for p = 1:nP
    for i = 1:nD
        for j = 1:nJ
            if c_pij(p, i, j) == 0
                continue;
            end
            base = (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK;
            f_obj(oYC + base + (1:nK)) = c_pij(p, i, j);
            f_obj(oYS + base + (1:nK)) = c_pij(p, i, j);
        end
    end
end

for p = 1:nP
    for k = 1:nK
        if f_pk(p, k) == 0
            continue;
        end
        for i = 1:nD
            for j = 1:nJ
                if c_pij(p, i, j) == 0
                    continue;
                end
                idx = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
                f_obj(idx) = f_obj(idx) + c_pij(p, i, j);
            end
        end
    end
end

%% ==================== 6. RÀNG BUỘC ĐẲNG THỨC ====================
fprintf('--- Ràng buộc đẳng thức ---\n');

nEq = nK + 2 * nDJK + nS;
est_nz = 70000;
ri = zeros(est_nz, 1);
ci = zeros(est_nz, 1);
vi = zeros(est_nz, 1);
nz = 0;
eqRow = 0;
beq = zeros(nEq, 1);

% (1.22) Mỗi HĐ tổ chức đúng 1 lần
for k = 1:nK
    eqRow = eqRow + 1;
    for i = 1:nD
        for j = 1:nJ
            nz = nz + 1;
            ri(nz) = eqRow;
            ci(nz) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
            vi(nz) = 1;
        end
    end
    beq(eqRow) = 1;
end

% (1.24) Đúng 1 Chủ tịch: sum_p yC = x
for i = 1:nD
    for j = 1:nJ
        for k = 1:nK
            eqRow = eqRow + 1;
            for p = 1:nP
                nz = nz + 1;
                ri(nz) = eqRow;
                ci(nz) = oYC + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi(nz) = 1;
            end
            nz = nz + 1;
            ri(nz) = eqRow;
            ci(nz) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
            vi(nz) = -1;
        end
    end
end

% (1.25) Đúng 1 Thư ký: sum_p yS = x
for i = 1:nD
    for j = 1:nJ
        for k = 1:nK
            eqRow = eqRow + 1;
            for p = 1:nP
                nz = nz + 1;
                ri(nz) = eqRow;
                ci(nz) = oYS + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi(nz) = 1;
            end
            nz = nz + 1;
            ri(nz) = eqRow;
            ci(nz) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
            vi(nz) = -1;
        end
    end
end

% (1.50) Mỗi SV vào đúng 1 HĐ
for s = 1:nS
    eqRow = eqRow + 1;
    for k = 1:nK
        nz = nz + 1;
        ri(nz) = eqRow;
        ci(nz) = oZ + (s - 1) * nK + k;
        vi(nz) = 1;
    end
    beq(eqRow) = 1;
end

Aeq = sparse(ri(1:nz), ci(1:nz), vi(1:nz), nEq, nVars);
fprintf('  Đẳng thức: %d hàng, %d nonzeros\n', nEq, nz);

%% ==================== 7. RÀNG BUỘC BẤT ĐẲNG THỨC ====================
fprintf('--- Ràng buộc bất đẳng thức ---\n');

est_nz2 = 120000;
ri2 = zeros(est_nz2, 1);
ci2 = zeros(est_nz2, 1);
vi2 = zeros(est_nz2, 1);
nz2 = 0;
iqRow = 0;
biq = [];

% (1.30) Không xung đột: sum_k (yC + yS + f*x) <= 1, ∀p,i,j rảnh
for p = 1:nP
    for i = 1:nD
        for j = 1:nJ
            if a_pij(p, i, j) == 0
                continue;
            end
            iqRow = iqRow + 1;
            for k = 1:nK
                nz2 = nz2 + 1;
                ri2(nz2) = iqRow;
                ci2(nz2) = oYC + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi2(nz2) = 1;

                nz2 = nz2 + 1;
                ri2(nz2) = iqRow;
                ci2(nz2) = oYS + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi2(nz2) = 1;

                if f_pk(p, k) == 1
                    nz2 = nz2 + 1;
                    ri2(nz2) = iqRow;
                    ci2(nz2) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
                    vi2(nz2) = 1;
                end
            end
            biq(iqRow) = 1; %#ok<AGROW>
        end
    end
end

% (1.51a) Mỗi HĐ >= 5 SV → -sum <= -5
for k = 1:nK
    iqRow = iqRow + 1;
    for s = 1:nS
        nz2 = nz2 + 1;
        ri2(nz2) = iqRow;
        ci2(nz2) = oZ + (s - 1) * nK + k;
        vi2(nz2) = -1;
    end
    biq(iqRow) = -5;
end

% (1.51b) Mỗi HĐ <= 6 SV
for k = 1:nK
    iqRow = iqRow + 1;
    for s = 1:nS
        nz2 = nz2 + 1;
        ri2(nz2) = iqRow;
        ci2(nz2) = oZ + (s - 1) * nK + k;
        vi2(nz2) = 1;
    end
    biq(iqRow) = 6;
end

% (1.53) SV không vào HĐ có GVHD là thành viên
% z[s][k] + sum_ij (yC[gs,i,j,k] + yS[gs,i,j,k] + f[gs,k]*x[i,j,k]) <= 1
for s = 1:nS
    gs = g_s(s);
    if gs < 1
        continue;
    end
    for k = 1:nK
        if fr_sk(s, k) == 0
            continue; % z = 0 by ub, skip
        end
        iqRow = iqRow + 1;
        nz2 = nz2 + 1;
        ri2(nz2) = iqRow;
        ci2(nz2) = oZ + (s - 1) * nK + k;
        vi2(nz2) = 1;
        for i = 1:nD
            for j = 1:nJ
                nz2 = nz2 + 1;
                ri2(nz2) = iqRow;
                ci2(nz2) = oYC + (gs - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi2(nz2) = 1;

                nz2 = nz2 + 1;
                ri2(nz2) = iqRow;
                ci2(nz2) = oYS + (gs - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi2(nz2) = 1;

                if f_pk(gs, k) == 1
                    nz2 = nz2 + 1;
                    ri2(nz2) = iqRow;
                    ci2(nz2) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
                    vi2(nz2) = 1;
                end
            end
        end
        biq(iqRow) = 1;
    end
end

A_ineq = sparse(ri2(1:nz2), ci2(1:nz2), vi2(1:nz2), iqRow, nVars);
b_ineq = biq(:);
fprintf('  Bất đẳng thức: %d hàng, %d nonzeros\n', iqRow, nz2);

%% ==================== 8. GIẢI ====================
fprintf('\n--- Giải MILP (%d biến, %d+%d ràng buộc) ---\n', nVars, nEq, iqRow);
options = optimoptions('intlinprog', ...
    'MaxTime', maxTime, ...
    'RelativeGapTolerance', 1e-4, ...
    'Display', 'iter');

[sol, fval, exitflag, output] = intlinprog( ...
    f_obj, intcon, A_ineq, b_ineq, Aeq, beq, lb, ub, options);
elapsed = toc(runTimer);
result.exitflag = exitflag;
result.elapsed_seconds = elapsed;
result.objective = fval;
result.message = output.message;

%% ==================== 9. THỐNG KÊ SOLVER ====================
fprintf('\n============ THỐNG KÊ SOLVER ============\n');
fprintf('Thời gian: %.1f giây\n', elapsed);
fprintf('Exit flag: %d\n', exitflag);
fprintf('Message: %s\n', output.message);
if isfield(output, 'numfeaspoints')
    fprintf('Nghiệm khả thi: %d\n', output.numfeaspoints);
end
if isfield(output, 'numnodes')
    fprintf('Nút duyệt: %d\n', output.numnodes);
end
if isfield(output, 'relativegap')
    fprintf('Relative gap: %.6f\n', output.relativegap);
end

%% ==================== 10. KẾT QUẢ ====================
% Một nghiệm nguyên có thể tồn tại dù hết thời gian (exitflag = 0).
% Chỉ xuất khi nghiệm thực sự thỏa toàn bộ ràng buộc.
validSolution = ~isempty(sol) && numel(sol) == nVars && ...
    all(isfinite(sol)) && all(abs(sol-round(sol)) <= 1e-5) && ...
    all(Aeq*sol-beq <= 1e-5) && all(Aeq*sol-beq >= -1e-5) && ...
    all(A_ineq*sol-b_ineq <= 1e-5) && ...
    all(sol >= lb-1e-5) && all(sol <= ub+1e-5);
if ~validSolution
    result.status = 'no_feasible_solution';
    fprintf('\nChưa có nghiệm nguyên khả thi để xuất. Exit flag = %d\n', exitflag);
    return;
end
if exitflag == 1
    result.status = 'optimal';
else
    result.status = 'feasible_not_proven_optimal';
end

sol = round(sol);
if any(Aeq*sol ~= beq) || any(A_ineq*sol > b_ineq) || any(sol < lb) || any(sol > ub)
    result.status = 'no_feasible_solution';
    result.message = 'Nghiệm sau làm tròn không thỏa các ràng buộc.';
    return;
end
fprintf('\n============ KẾT QUẢ ============\n');
fprintf('Hàm mục tiêu: %.2f\n\n', fval);

sessions = {'Sáng', 'Chiều'};
hd_info = zeros(nK, 5); % [k, day_idx, session, chair, sec]

for k = 1:nK
    for i = 1:nD
        for j = 1:nJ
            if sol(oX + (i - 1) * nJ * nK + (j - 1) * nK + k) > 0.5
                chair = 0;
                sec = 0;
                rev = 0;
                for p = 1:nP
                    if sol(oYC + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k) > 0.5
                        chair = p;
                    end
                    if sol(oYS + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k) > 0.5
                        sec = p;
                    end
                    if f_pk(p, k) == 1
                        rev = p;
                    end
                end
                hd_info(k, :) = [k i j chair sec];

                sv_cnt = 0;
                for s = 1:nS
                    if sol(oZ + (s - 1) * nK + k) > 0.5
                        sv_cnt = sv_cnt + 1;
                    end
                end

                fprintf('HĐ %2d | Ngày %2d %-5s | CT: %-25s PB: %-25s TK: %-25s | %d SV\n', ...
                    k, days_arr(i), sessions{j}, ...
                    lect_names(chair), lect_names(rev), lect_names(sec), sv_cnt);
            end
        end
    end
end

%% ==================== 11. XUẤT EXCEL ====================
fprintf('\n--- Xuất Excel ---\n');

% Sort by day, session
[~, ord] = sortrows(hd_info(:, 2:3));
hd_data = cell(nK, 7);
for idx = 1:nK
    k  = hd_info(ord(idx), 1);
    di = hd_info(ord(idx), 2);
    ji = hd_info(ord(idx), 3);
    ch = hd_info(ord(idx), 4);
    se = hd_info(ord(idx), 5);
    rv = find(f_pk(:, k) == 1, 1);

    sv_cnt = 0;
    for s = 1:nS
        if sol(oZ + (s - 1) * nK + k) > 0.5
            sv_cnt = sv_cnt + 1;
        end
    end

    hd_data{idx, 1} = k;
    hd_data{idx, 2} = days_arr(di);
    hd_data{idx, 3} = sessions{ji};
    hd_data{idx, 4} = char(lect_names(ch));
    hd_data{idx, 5} = char(lect_names(rv));
    hd_data{idx, 6} = char(lect_names(se));
    hd_data{idx, 7} = sv_cnt;
end

hd_header = {'Hội đồng', 'Ngày', 'Buổi', 'Chủ tịch', 'Phản biện', 'Thư ký', 'Số SV'};
hd_table = [hd_header; hd_data];

sv_data = {};
stt = 0;
for idx = 1:nK
    k  = hd_info(ord(idx), 1);
    di = hd_info(ord(idx), 2);
    ji = hd_info(ord(idx), 3);
    for s = 1:nS
        if sol(oZ + (s - 1) * nK + k) > 0.5
            stt = stt + 1;
            sv_data{stt, 1} = stt; %#ok<AGROW>
            sv_data{stt, 2} = char(sv_codes(s));
            sv_data{stt, 3} = char(sv_names(s));
            sv_data{stt, 4} = k;
            sv_data{stt, 5} = days_arr(di);
            sv_data{stt, 6} = sessions{ji};
        end
    end
end

sv_header = {'STT', 'Mã SV', 'Họ tên', 'Hội đồng', 'Ngày', 'Buổi'};
sv_table = [sv_header; sv_data];

outputDir = fileparts(OUTPUT_FILE);
if ~isempty(outputDir) && ~isfolder(outputDir)
    mkdir(outputDir);
end
if isempty(outputDir), outputDir = pwd; end
temporaryOutput = [tempname(outputDir) '.xlsx'];
writecell(hd_table, temporaryOutput, 'Sheet', 'LichHoiDong');
writecell(sv_table, temporaryOutput, 'Sheet', 'PhanCongSV');
movefile(temporaryOutput, OUTPUT_FILE, 'f');
fprintf('  Đã xuất: %s\n', OUTPUT_FILE);
result.output_file = OUTPUT_FILE;
fprintf('Tổng thời gian: %.1f giây\n', toc(runTimer));

end

%% ==================== HÀM PHỤ TRỢ ====================
function idx = find_lect(name, names)
    name = strtrim(name);
    % Exact
    idx = find(names == name, 1);
    if ~isempty(idx)
        return;
    end
    % Normalize whitespace
    nn = regexprep(name, '\s+', ' ');
    for i = 1:length(names)
        if regexprep(names(i), '\s+', ' ') == nn
            idx = i;
            return;
        end
    end
    % Strip all spaces
    ns = regexprep(name, '\s', '');
    for i = 1:length(names)
        if strcmp(regexprep(char(names(i)), '\s', ''), char(ns))
            idx = i;
            return;
        end
    end
    idx = 0;
end

function v = cfg(s, name, defaultValue)
if isfield(s, name) && ~isempty(s.(name))
    v = s.(name);
else
    v = defaultValue;
end
end

function tf = blank_cell(v)
if isempty(v)
    tf = true;
elseif ischar(v) || isstring(v)
    tf = all(ismissing(string(v))) || all(strlength(strtrim(string(v))) == 0);
elseif isnumeric(v)
    tf = all(isnan(v));
else
    tf = all(ismissing(v));
end
end
