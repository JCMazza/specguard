"""Size limit for the project files that rules read whole."""

# Hand-written sources and lock files stay far below this. Anything larger is generated
# or binary, and loading it would cost memory without telling a gate anything.
MAX_READ_BYTES = 2_000_000
