"""Local interactive preview, isolated from the production MySQL settings."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'backend'))
from app.config import Settings
from app.main import create_app
import uvicorn


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8877)
    args = parser.parse_args()
    directory = ROOT / 'preview-data'
    directory.mkdir(exist_ok=True)
    settings = Settings(database_url='sqlite:///' + (directory / 'preview.sqlite').as_posix(),
                        storage_dir=directory / 'files', frontend_dir=ROOT / 'frontend' / 'dist', provider='codex')
    app = create_app(settings)
    print(f'Local preview: http://127.0.0.1:{args.port}/?preview=1', flush=True)
    print('Preview database: SQLite. Production configuration remains MySQL.', flush=True)
    uvicorn.run(app, host='127.0.0.1', port=args.port)


if __name__ == '__main__':
    main()
