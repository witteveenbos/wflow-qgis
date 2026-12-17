import logging
from contextlib import ExitStack, contextmanager
from pathlib import Path


@contextmanager
def single_threaded_dask():
    """Run dask computations in the calling thread for the duration of the block.

    HydroMT writes netCDF files through dask. Its worker threads would otherwise run
    inside the QGIS process, next to QGIS's own native threads. The previous dask
    configuration is restored on exit. Must be used after dask is installed.
    """
    import dask

    with dask.config.set(scheduler="synchronous"):
        yield


@contextmanager
def hydromt_logging(feedback, log_file: Path | None = None):
    """Forward the HydroMT log to the QGIS feedback panel (and optionally to a file).

    All handlers and the logger level are restored on exit, so repeated runs do not
    duplicate log lines or keep the log file open. Must be used after hydromt is
    imported successfully.

    Args:
        feedback (QgsProcessingFeedback): feedback to push the log messages to.
        log_file (Path | None): when given, the full DEBUG log is also written to this file.
    """
    from hydromt import log

    hydromt_logger = logging.getLogger("hydromt")
    previous_level = hydromt_logger.level
    handler = QgsFeedbackHandler(feedback)
    handler.setLevel(logging.INFO)
    hydromt_logger.setLevel(logging.DEBUG if log_file is not None else logging.INFO)
    hydromt_logger.addHandler(handler)
    try:
        with ExitStack() as stack:
            if log_file is not None:
                stack.enter_context(log.to_file(log_file, log_level=logging.DEBUG))
            yield
    finally:
        hydromt_logger.removeHandler(handler)
        hydromt_logger.setLevel(previous_level)


@contextmanager
def wflow_model(feedback, input_path: Path, log_file: Path | None = None):
    """Open a wflow model for use inside a QGIS algorithm.

    Facade that combines :func:`hydromt_logging`, :func:`single_threaded_dask` and the
    ``WflowSbmModel`` context manager, in that order. On exit the netCDF files of the
    model are closed, dask and logging are restored and the log file is released.
    Must be used after hydromt_wflow is installed.

    Example:
        with wflow_model(
            feedback=feedback,
            input_path=input_path,
            log_file=base_path / "logging.log"
        ) as model:
            model.setup_gauges(...)
            model.root.set(path=base_path, mode="w")
            model.write()

    Args:
        feedback (QgsProcessingFeedback): feedback to push the HydroMT log messages to.
        input_path (Path): path of the wflow .toml file. Its folder is the model root.
        log_file (Path | None): when given, the full DEBUG log is also written to this file.

    Yields:
        WflowSbmModel: the model, opened in read mode with its components already read.
    """
    from hydromt_wflow import WflowSbmModel

    input_path = Path(input_path)
    with (
        hydromt_logging(feedback, log_file),
        single_threaded_dask(),
        WflowSbmModel(
            root=input_path.parent,
            mode="r",
            config_filename=input_path.name,
        ) as model,
    ):
        model.read()
        yield model
