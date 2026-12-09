function solve_coupled_json(config_file, result_file)
% File-based JSON boundary shared by Engine and local batch execution.
timer = tic;
try
    config = jsondecode(fileread(config_file));
    result = solve_coupled_web(config);
catch ME
    result = struct('status', 'error', 'message', ME.message, ...
        'error_id', ME.identifier, 'output_file', '');
    fprintf(2, '%s\n', getReport(ME, 'extended', 'hyperlinks', 'off'));
end
result.total_elapsed_seconds = toc(timer);
temp_file = [char(result_file) '.tmp'];
fid = fopen(temp_file, 'w', 'n', 'UTF-8');
if fid < 0, error('scheduler:ResultWrite', 'Cannot write result JSON.'); end
cleanup = onCleanup(@() fclose(fid));
fprintf(fid, '%s', jsonencode(result));
clear cleanup;
movefile(temp_file, result_file, 'f');
end
