Set-Location $PSScriptRoot
& ..\batteryflex\.venv\Scripts\python.exe -m dotenv -f ..\batteryflex\.env run --no-override -- ..\batteryflex\.venv\Scripts\python.exe -m streamlit run mobile.py --server.address localhost --server.port 8512 --server.headless true
