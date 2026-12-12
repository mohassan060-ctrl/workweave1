"""Local launcher. Configure AI via the browser's AI Connectors screen."""
from pathlib import Path
import uvicorn
if __name__=='__main__':
    print('WorkWeave v0.13.0 — open http://127.0.0.1:8000 and use AI Connectors.')
    uvicorn.run('main:app',app_dir=str(Path(__file__).resolve().parent/'backend'),host='127.0.0.1',port=8000)
