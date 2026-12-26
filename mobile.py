"""Mobile entry point for Streamlit Community Cloud."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
from batteryflex.ui.mobile import main

main()
