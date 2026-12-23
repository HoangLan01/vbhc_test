"""Khởi động hệ thống vận hành văn bản: React frontend và FastAPI backend."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/govdoc/backend'))
from govdoc_api import create_app


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--pipeline', choices=['default', 'research'], default='default',
                        help='research: thử extractor structured và routing hybrid cục bộ.')
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'data/operational',
                        help='Thư mục dữ liệu vận hành, độc lập corpus nghiên cứu.')
    args = parser.parse_args()
    import uvicorn
    print(f'Hệ thống điều hành văn bản: http://127.0.0.1:{args.port}')
    uvicorn.run(create_app(args.data_dir, pipeline=args.pipeline), host='127.0.0.1', port=args.port)


if __name__ == '__main__':
    main()
