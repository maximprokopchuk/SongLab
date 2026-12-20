"""Private local worker: JSON-lines over pipes, no network listener."""
from .worker import main
if __name__ == '__main__':
    main()
