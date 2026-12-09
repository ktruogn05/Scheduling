"""Run the JSON bridge through Engine, or local MATLAB -batch if unavailable."""
import importlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys

from services.jobs import read_json

MATLAB_SOURCE = Path(__file__).resolve().parents[1]


class LiveLog(io.StringIO):
    """Engine requires StringIO; forward writes without retaining an unbounded buffer."""
    def write(self, value):
        sys.stdout.write(value)
        sys.stdout.flush()
        return len(value)


def engine_module():
    try:
        return importlib.import_module('matlab.engine')
    except ImportError:
        executable = shutil.which('matlab')
        root = Path(os.environ['MATLAB_ROOT']) if os.environ.get('MATLAB_ROOT') else (Path(executable).parent.parent if executable else None)
        if root:
            dist = root/'extern'/'engines'/'python'/'dist'
            if dist.is_dir():
                sys.path.insert(0,str(dist))
                importlib.invalidate_caches()
                return importlib.import_module('matlab.engine')
        raise


def main(run):
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    run = Path(run).resolve()
    mode = read_json(run/'metadata.json').get('engine_mode','auto')
    module = None
    if mode != 'batch':
        try:
            module = engine_module()
        except (ImportError,RuntimeError,OSError) as exc:
            if mode == 'engine':
                raise
            print(f'Engine unavailable; using local MATLAB -batch: {exc}',flush=True)
    if module:
        print('Starting MATLAB Engine...',flush=True)
        engine = module.start_matlab('-nodesktop -nosplash')
        try:
            print('MATLAB Engine ready; calling solver.',flush=True)
            engine.addpath(str(MATLAB_SOURCE),nargout=0)
            engine.solve_coupled_json(str(run/'config.json'),str(run/'result.json'),
                                      nargout=0,stdout=LiveLog(),stderr=LiveLog())
        finally:
            engine.quit()
    else:
        executable = shutil.which('matlab')
        if not executable:
            raise RuntimeError('Không tìm thấy MATLAB. Thêm thư mục MATLAB/bin vào PATH.')
        quote = lambda p: "'"+str(p).replace("'","''")+"'"
        command = f"addpath({quote(MATLAB_SOURCE)}); solve_coupled_json({quote(run/'config.json')},{quote(run/'result.json')});"
        print('Starting MATLAB batch...',flush=True)
        subprocess.run([executable,'-wait','-batch',command],check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)


if __name__ == '__main__':
    main(sys.argv[1])
