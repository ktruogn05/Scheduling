function solve_coupled()
% solve_coupled.m
% Xếp lịch hội đồng bảo vệ luận văn — Mô hình LIÊN KẾT (1.55)
% laplich(v3).pdf — Giải đồng thời BT1 + BT2
% Đọc trực tiếp từ .xlsx, giải bằng intlinprog (Optimization Toolbox)

clc;
tic;
fprintf('============================================\n');
fprintf('  XẾP LỊCH HỘI ĐỒNG BẢO VỆ LUẬN VĂN\n');
fprintf('  Mô hình LIÊN KẾT (1.55) — intlinprog\n');
fprintf('============================================\n\n');

%% ==================== 1. CONFIG ====================
SCHEDULE_FILE = 'Danh sách lịch trống của giảng viên.xlsx';
DEGREE_FILE   = 'Danh sách học vị giảng viên.xlsx';
REVIEWER_FILE = 'Ma trận phản biện hội đồng.xlsx';
STUDENT_FILE  = 'Danh sách quan hệ giảng viên sinh viên.xlsx';
OUTPUT_FILE   = 'KetQua_LienKet.xlsx';

nP = 54;   % Số giảng viên
nD = 9;    % Số ngày
nJ = 2;    % Số buổi / ngày (1 = sáng, 2 = chiều)
nK = 29;   % Số hội đồng
nS = 171;  % Số sinh viên

M_pen = 10; % Hệ số phạt khác ngày
days_arr = [3 4 5 7 8 9 10 11 12];

%% ==================== 2. ĐỌC DỮ LIỆU ====================
fprintf('--- Đọc dữ liệu ---\n');

% --- 2.1 Học vị & mã nhân sự ---
deg_raw = readcell(DEGREE_FILE);
lect_names = strings(nP, 1);
lect_codes = strings(nP, 1);
q_p = zeros(nP, 1);

for p = 1:nP
    lect_codes(p) = strtrim(string(deg_raw{p+1, 1}));
    lect_names(p) = strtrim(string(deg_raw{p+1, 2}));
    val = deg_raw{p+1, 3};
    if isnumeric(val) && ~isnan(val)
        q_p(p) = val;
    end
end
fprintf('  GV: %d (TS+: %d, ThS: %d)\n', nP, sum(q_p == 1), sum(q_p == 0));

% --- 2.2 Lịch trống ---
avail_raw = readcell(SCHEDULE_FILE, 'Sheet', 'lịch trống');
a_pij = zeros(nP, nD, nJ);

for p = 1:nP
    r = p + 2;
    for d = 1:nD
        for j = 1:nJ
            c = 2 + (d-1)*2 + j;
            if r > size(avail_raw, 1) || c > size(avail_raw, 2)
                continue;
            end
            val = avail_raw{r, c};
            if isnumeric(val) && ~isnan(val) && val == 1
                a_pij(p, d, j) = 1;
            elseif (ischar(val) || isstring(val)) && strcmpi(strtrim(string(val)), 'x')
                a_pij(p, d, j) = 1;
            end
        end
    end
end
fprintf('  Lịch trống: %d / %d\n', sum(a_pij(:)), nP * nD * nJ);

% --- 2.3 Ma trận phản biện ---
rev_raw = readcell(REVIEWER_FILE);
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
stu_raw = readcell(STUDENT_FILE, 'Sheet', 'HTTT');
r_s = zeros(nS, 1);
g_s = zeros(nS, 1);
sv_names = strings(nS, 1);
sv_codes = strings(nS, 1);

sc = 0;
for row = 2:size(stu_raw, 1)
    if ismissing(stu_raw{row, 1})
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
fprintf('  SV: %d, GVHD ngoài 54: %d\n', sc, sum(g_s == 0));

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
    'MaxTime', 3600, ...
    'RelativeGapTolerance', 1e-4, ...
    'Display', 'iter');

[sol, fval, exitflag, output] = intlinprog( ...
    f_obj, intcon, A_ineq, b_ineq, Aeq, beq, lb, ub, options);
elapsed = toc;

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
if exitflag ~= 1 && exitflag ~= 2
    fprintf('\nKHÔNG TÌM ĐƯỢC NGHIỆM! Exit flag = %d\n', exitflag);
    return;
end

sol = round(sol);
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

if isfile(OUTPUT_FILE)
    delete(OUTPUT_FILE);
end
writecell(hd_table, OUTPUT_FILE, 'Sheet', 'LichHoiDong');
writecell(sv_table, OUTPUT_FILE, 'Sheet', 'PhanCongSV');
fprintf('  Đã xuất: %s\n', OUTPUT_FILE);
fprintf('Tổng thời gian: %.1f giây\n', toc);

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
