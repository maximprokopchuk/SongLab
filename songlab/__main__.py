"""Private local worker: JSON-lines over pipes, no network listener."""
import os
if os.name == "nt":
    os.environ["OPENBLAS_NUM_THREADS"]="1"
    os.environ["MKL_NUM_THREADS"]="4"
    os.environ["OMP_NUM_THREADS"]="4"
from .worker import main
if __name__ == '__main__':
    main()
