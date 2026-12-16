# Shared infrastructure

Common Docker Compose stack, configuration, datasets, runtime images, Hive SQL, scripts and tests for the six labs. Run shared Make targets here; use the [chapter guide](../README.md) for the learning path. Each lab has its own notebooks and Makefile. Jupyter mounts this directory at `/workspace` and each lab at `/workspace/<lab-name>`. See [validation](VALIDATION.md).
