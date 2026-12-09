function solve_sequential()
% solve_sequential.m
% Xếp lịch hội đồng bảo vệ luận văn — Mô hình TUẦN TỰ
% laplich(v3).pdf — Giải 2 giai đoạn:
%   Giai đoạn 1 (BT1): Lập lịch HĐ + phân công CT/TK
%   Giai đoạn 2 (BT2): Phân công SV (dựa trên nghiệm BT1)
% Đọc trực tiếp từ .xlsx, giải bằng intlinprog (Optimization Toolbox)

clc;
tic;
fprintf('============================================\n');
fprintf('  XẾP LỊCH HỘI ĐỒNG BẢO VỆ LUẬN VĂN\n');
fprintf('  Mô hình TUẦN TỰ (2 giai đoạn)\n');
fprintf('  MILP Solver (intlinprog)\n');
fprintf('============================================\n\n');

%% ==================== 1. CONFIG ====================
SCHEDULE_FILE = 'Danh sách lịch trống của giảng viên.xlsx';
DEGREE_FILE   = 'Danh sách học vị giảng viên.xlsx';
REVIEWER_FILE = 'Ma trận phản biện hội đồng.xlsx';
STUDENT_FILE  = 'Danh sách quan hệ giảng viên sinh viên.xlsx';
OUTPUT_FILE   = 'KetQua_TuanTu.xlsx';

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

% f_{r_s, k}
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

%% =========================================================================
% GIAI ĐOẠN 1 — BÀI TOÁN 1
% Lập lịch hội đồng + Phân công Chủ tịch / Thư ký
%% =========================================================================
fprintf('\n========== GIAI ĐOẠN 1: BÀI TOÁN 1 ==========\n');

nDJK = nD * nJ * nK;      % 522
nY = nP * nDJK;           % 28188
nVars1 = nDJK + 2 * nY;   % 56898

oX = 0;
oYC = nDJK;
oYS = nDJK + nY;

intcon1 = 1:nVars1;
lb1 = zeros(nVars1, 1);
ub1 = ones(nVars1, 1);

% --- Upper bounds (1.26)(1.27)(1.29) ---
for p = 1:nP
    for i = 1:nD
        for j = 1:nJ
            base = (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK;
            rng = base + (1:nK);
            if a_pij(p, i, j) == 0
                ub1(oYC + rng) = 0;
                ub1(oYS + rng) = 0;
            end
            if q_p(p) == 0
                ub1(oYC + rng) = 0;
            end
        end
    end
end

% (1.28) PB phải rảnh
for k = 1:nK
    pb = find(f_pk(:, k) == 1, 1);
    if isempty(pb)
        continue;
    end
    for i = 1:nD
        for j = 1:nJ
            if a_pij(pb, i, j) == 0
                ub1(oX + (i - 1) * nJ * nK + (j - 1) * nK + k) = 0;
            end
        end
    end
end

act1 = sum(ub1 > 0);
fprintf('  Biến BT1: %d (active: %d)\n', nVars1, act1);

% --- Hàm mục tiêu (1.35) ---
f1 = zeros(nVars1, 1);
for p = 1:nP
    for i = 1:nD
        for j = 1:nJ
            if c_pij(p, i, j) == 0
                continue;
            end
            base = (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK;
            f1(oYC + base + (1:nK)) = c_pij(p, i, j);
            f1(oYS + base + (1:nK)) = c_pij(p, i, j);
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
                f1(idx) = f1(idx) + c_pij(p, i, j);
            end
        end
    end
end

% --- Ràng buộc đẳng thức BT1: (1.22)(1.24)(1.25) ---
nEq1 = nK + 2 * nDJK;
est = 65000;
ri = zeros(est, 1);
ci = zeros(est, 1);
vi = zeros(est, 1);
nz = 0;
eqR = 0;
beq1 = zeros(nEq1, 1);

% (1.22)
for k = 1:nK
    eqR = eqR + 1;
    for i = 1:nD
        for j = 1:nJ
            nz = nz + 1;
            ri(nz) = eqR;
            ci(nz) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
            vi(nz) = 1;
        end
    end
    beq1(eqR) = 1;
end

% (1.24)
for i = 1:nD
    for j = 1:nJ
        for k = 1:nK
            eqR = eqR + 1;
            for p = 1:nP
                nz = nz + 1;
                ri(nz) = eqR;
                ci(nz) = oYC + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi(nz) = 1;
            end
            nz = nz + 1;
            ri(nz) = eqR;
            ci(nz) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
            vi(nz) = -1;
        end
    end
end

% (1.25)
for i = 1:nD
    for j = 1:nJ
        for k = 1:nK
            eqR = eqR + 1;
            for p = 1:nP
                nz = nz + 1;
                ri(nz) = eqR;
                ci(nz) = oYS + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi(nz) = 1;
            end
            nz = nz + 1;
            ri(nz) = eqR;
            ci(nz) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
            vi(nz) = -1;
        end
    end
end

Aeq1 = sparse(ri(1:nz), ci(1:nz), vi(1:nz), nEq1, nVars1);
fprintf('  Đẳng thức BT1: %d hàng\n', nEq1);

% --- Ràng buộc bất đẳng thức BT1: (1.30) ---
est2 = 80000;
ri2 = zeros(est2, 1);
ci2 = zeros(est2, 1);
vi2 = zeros(est2, 1);
nz2 = 0;
iqR = 0;
biq1 = [];

for p = 1:nP
    for i = 1:nD
        for j = 1:nJ
            if a_pij(p, i, j) == 0
                continue;
            end
            iqR = iqR + 1;
            for k = 1:nK
                nz2 = nz2 + 1;
                ri2(nz2) = iqR;
                ci2(nz2) = oYC + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi2(nz2) = 1;

                nz2 = nz2 + 1;
                ri2(nz2) = iqR;
                ci2(nz2) = oYS + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k;
                vi2(nz2) = 1;

                if f_pk(p, k) == 1
                    nz2 = nz2 + 1;
                    ri2(nz2) = iqR;
                    ci2(nz2) = oX + (i - 1) * nJ * nK + (j - 1) * nK + k;
                    vi2(nz2) = 1;
                end
            end
            biq1(iqR) = 1; %#ok<AGROW>
        end
    end
end

A_iq1 = sparse(ri2(1:nz2), ci2(1:nz2), vi2(1:nz2), iqR, nVars1);
b_iq1 = biq1(:);
fprintf('  Bất đẳng thức BT1: %d hàng\n', iqR);

% --- Giải BT1 ---
fprintf('  Giải BT1 (%d biến)...\n', nVars1);
opts1 = optimoptions('intlinprog', ...
    'MaxTime', 3600, ...
    'RelativeGapTolerance', 1e-4, ...
    'Display', 'iter');

t1 = tic;
[sol1, fval1, ef1, out1] = intlinprog( ...
    f1, intcon1, A_iq1, b_iq1, Aeq1, beq1, lb1, ub1, opts1);
elapsed1 = toc(t1);

fprintf('\n  BT1 — Exit flag: %d, Thời gian: %.1f giây\n', ef1, elapsed1);
fprintf('  BT1 — Hàm mục tiêu: %.2f\n', fval1);
if isfield(out1, 'message')
    fprintf('  %s\n', out1.message);
end
nfp1 = 0;
if isfield(out1, 'numfeaspoints')
    nfp1 = out1.numfeaspoints;
    fprintf('  BT1 — Số nghiệm khả thi tìm được: %d\n', nfp1);
end

if ef1 ~= 1 && ef1 ~= 2
    fprintf('\nBT1 KHÔNG TÌM ĐƯỢC NGHIỆM!\n');
    return;
end

sol1 = round(sol1);

% --- Trích xuất nghiệm BT1 ---
fprintf('\n--- Nghiệm BT1 ---\n');
sessions = {'Sáng', 'Chiều'};
hd_info = zeros(nK, 5); % [k, day_idx, session, chair, sec]

for k = 1:nK
    for i = 1:nD
        for j = 1:nJ
            if sol1(oX + (i - 1) * nJ * nK + (j - 1) * nK + k) > 0.5
                chair = 0;
                sec = 0;
                rev = 0;
                for p = 1:nP
                    if sol1(oYC + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k) > 0.5
                        chair = p;
                    end
                    if sol1(oYS + (p - 1) * nDJK + (i - 1) * nJ * nK + (j - 1) * nK + k) > 0.5
                        sec = p;
                    end
                    if f_pk(p, k) == 1
                        rev = p;
                    end
                end
                hd_info(k, :) = [k i j chair sec];
                fprintf('  HĐ %2d | Ngày %2d %-5s | CT: %-20s PB: %-20s TK: %s\n', ...
                    k, days_arr(i), sessions{j}, ...
                    lect_names(chair), lect_names(rev), lect_names(sec));
            end
        end
    end
end

%% =========================================================================
% GIAI ĐOẠN 2 — BÀI TOÁN 2
% Phân công sinh viên
%% =========================================================================
fprintf('\n========== GIAI ĐOẠN 2: BÀI TOÁN 2 ==========\n');

% --- Tính b_{g_s, k}* từ nghiệm BT1 ---
% b_{g_s, k} = 1 nếu GVHD g_s là thành viên HĐ k (CT / TK / PB)
b_gsk = zeros(nS, nK);
for s = 1:nS
    gs = g_s(s);
    if gs < 1
        continue;
    end
    for k = 1:nK
        % Check CT
        if hd_info(k, 4) == gs
            b_gsk(s, k) = 1;
            continue;
        end
        % Check TK
        if hd_info(k, 5) == gs
            b_gsk(s, k) = 1;
            continue;
        end
        % Check PB
        if f_pk(gs, k) == 1
            b_gsk(s, k) = 1;
        end
    end
end
fprintf('  Xung đột GVHD-HĐ: %d cặp\n', sum(b_gsk(:)));

% --- Biến BT2: z[s][k] ---
nVars2 = nS * nK; % 4959
intcon2 = 1:nVars2;
lb2 = zeros(nVars2, 1);
ub2 = ones(nVars2, 1);

% Upper bounds: (1.52) fr_sk = 0 → z = 0
for s = 1:nS
    for k = 1:nK
        if fr_sk(s, k) == 0
            ub2((s - 1) * nK + k) = 0;
        end
    end
end

% Upper bounds: (1.53) b_{g_s,k}* = 1 → z = 0
for s = 1:nS
    for k = 1:nK
        if b_gsk(s, k) == 1
            ub2((s - 1) * nK + k) = 0;
        end
    end
end

act2 = sum(ub2 > 0);
fprintf('  Biến BT2: %d (active: %d)\n', nVars2, act2);

% --- Hàm mục tiêu BT2: feasibility (min 0) ---
f2 = zeros(nVars2, 1);

% --- Ràng buộc đẳng thức BT2: (1.50) ---
nEq2 = nS;
ri3 = zeros(nS * nK, 1);
ci3 = zeros(nS * nK, 1);
vi3 = zeros(nS * nK, 1);
nz3 = 0;
beq2 = ones(nEq2, 1);

for s = 1:nS
    for k = 1:nK
        nz3 = nz3 + 1;
        ri3(nz3) = s;
        ci3(nz3) = (s - 1) * nK + k;
        vi3(nz3) = 1;
    end
end
Aeq2 = sparse(ri3(1:nz3), ci3(1:nz3), vi3(1:nz3), nEq2, nVars2);

% --- Ràng buộc bất đẳng thức BT2: (1.51) ---
% (1.51a) sum_s z[s][k] >= 5 → -sum <= -5
% (1.51b) sum_s z[s][k] <= 6
nIq2 = 2 * nK;
ri4 = zeros(2 * nK * nS, 1);
ci4 = zeros(2 * nK * nS, 1);
vi4 = zeros(2 * nK * nS, 1);
nz4 = 0;
biq2 = zeros(nIq2, 1);

iqR2 = 0;
for k = 1:nK
    % >= 5
    iqR2 = iqR2 + 1;
    for s = 1:nS
        nz4 = nz4 + 1;
        ri4(nz4) = iqR2;
        ci4(nz4) = (s - 1) * nK + k;
        vi4(nz4) = -1;
    end
    biq2(iqR2) = -5;

    % <= 6
    iqR2 = iqR2 + 1;
    for s = 1:nS
        nz4 = nz4 + 1;
        ri4(nz4) = iqR2;
        ci4(nz4) = (s - 1) * nK + k;
        vi4(nz4) = 1;
    end
    biq2(iqR2) = 6;
end

A_iq2 = sparse(ri4(1:nz4), ci4(1:nz4), vi4(1:nz4), nIq2, nVars2);
fprintf('  Ràng buộc BT2: %d đẳng thức, %d bất đẳng thức\n', nEq2, nIq2);

% --- Giải BT2 ---
fprintf('  Giải BT2 (%d biến)...\n', nVars2);
opts2 = optimoptions('intlinprog', ...
    'MaxTime', 600, ...
    'RelativeGapTolerance', 1e-4, ...
    'Display', 'iter');

t2 = tic;
[sol2, ~, ef2, out2] = intlinprog( ...
    f2, intcon2, A_iq2, biq2, Aeq2, beq2, lb2, ub2, opts2);
elapsed2 = toc(t2);

fprintf('\n  BT2 — Exit flag: %d, Thời gian: %.1f giây\n', ef2, elapsed2);
if isfield(out2, 'message')
    fprintf('  %s\n', out2.message);
end
nfp2 = 0;
if isfield(out2, 'numfeaspoints')
    nfp2 = out2.numfeaspoints;
    fprintf('  BT2 — Số nghiệm khả thi tìm được: %d\n', nfp2);
end

if ef2 ~= 1 && ef2 ~= 2
    fprintf('\nBT2 KHÔNG TÌM ĐƯỢC NGHIỆM!\n');
    fprintf('Gợi ý: Mô hình tuần tự có thể bị infeasible ở BT2.\n');
    fprintf('Thử mô hình liên kết (solve_coupled.m) để giải đồng thời.\n');
    return;
end

sol2 = round(sol2);

%% ==================== THỐNG KÊ ====================
total_time = toc;
fprintf('\n============ THỐNG KÊ ============\n');
fprintf('BT1: %.1f giây, objective = %.2f\n', elapsed1, fval1);
fprintf('BT2: %.1f giây (feasibility)\n', elapsed2);
fprintf('Tổng thời gian: %.1f giây\n', total_time);
fprintf('Số nghiệm khả thi: BT1 = %d, BT2 = %d\n', nfp1, nfp2);

%% ==================== KẾT QUẢ ====================
fprintf('\n============ KẾT QUẢ ============\n');

for k = 1:nK
    i  = hd_info(k, 2);
    j  = hd_info(k, 3);
    ch = hd_info(k, 4);
    se = hd_info(k, 5);
    rv = find(f_pk(:, k) == 1, 1);

    sv_cnt = 0;
    for s = 1:nS
        if sol2((s - 1) * nK + k) > 0.5
            sv_cnt = sv_cnt + 1;
        end
    end

    fprintf('HĐ %2d | Ngày %2d %-5s | CT: %-25s PB: %-25s TK: %-25s | %d SV\n', ...
        k, days_arr(i), sessions{j}, ...
        lect_names(ch), lect_names(rv), lect_names(se), sv_cnt);
end

%% ==================== XUẤT EXCEL ====================
fprintf('\n--- Xuất Excel ---\n');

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
        if sol2((s - 1) * nK + k) > 0.5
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
        if sol2((s - 1) * nK + k) > 0.5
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
fprintf('Tổng thời gian: %.1f giây\n', total_time);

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
