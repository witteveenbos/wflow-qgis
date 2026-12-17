import re
import typing
from pathlib import Path

from qgis.core import (
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingContext,
    QgsProcessingFeedback,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterString,
)

from ..functions.file_utils import path_from_feature_layer
from . import AlgorithmBase
from .context_managers import wflow_model


class AddGaugesAlgorithm(AlgorithmBase):

    __NAME__ = "Add gauge locations"
    __GROUP__ = "Wflow"

    BASE = "BASE"
    INPUT = "INPUT"
    GAUGE_VECTOR = "GAUGE_VECTOR"
    GAUGE_NAME_FIELD = "GAUGE_NAME_FIELD"
    BASE_NAME = "BASE_NAME"
    SNAP_TO_RIVER = "SNAP_TO_RIVER"
    DERIVE_SUBCATCHMENTS = "DERIVE_SUBCATCHMENTS"
    TARGET = "TARGET"


    PROGRESS_REGEX = re.compile(r"(\d+)\% Completed")

    def flags(self):
        # HydroMT (netCDF/HDF5, numba, dask threads) is loaded in the QGIS process. Run in the
        # main thread instead of a QGIS worker thread to avoid native thread-teardown crashes.
        return super().flags() | QgsProcessingAlgorithm.Flag.FlagNoThreading

    def init_algorithm(self, config):
        # We add the input vector features source. It can have any kind of
        # geometry.
        self.addParameter(
            QgsProcessingParameterFile(
                name=self.INPUT,
                description=self.tr('Input .toml-file of wflow'),
                extension="toml"
            )
        )

        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.GAUGE_VECTOR,
                self.tr('Add gauges from vector layer'),
                [QgsProcessing.TypeVectorPoint],
            )
        )
        self.addParameter(
            QgsProcessingParameterField(
                name=self.GAUGE_NAME_FIELD,
                description=self.tr('Field with the name of the gauges'),
                parentLayerParameterName=self.GAUGE_VECTOR,
                type=QgsProcessingParameterField.String,
            )
        )
        self.addParameter(
            QgsProcessingParameterString(
                name=self.BASE_NAME,
                description=self.tr('Use base name for the gauges function'),
                defaultValue="gauges",
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                name=self.SNAP_TO_RIVER,
                description=self.tr('Snap to river'),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                name=self.DERIVE_SUBCATCHMENTS,
                description=self.tr('Derive subcatchments'),
                defaultValue=True,
            )
        )

        # Destination folder for the updated wflow model
        self.addParameter(
            QgsProcessingParameterFolderDestination(
                self.TARGET,
                self.tr('Target folder for the wflow model with the gauges')
            )
        )

    def process_algorithm(
        self,
        parameters: dict[str, typing.Any],
        context: QgsProcessingContext,
        feedback: QgsProcessingFeedback | None
    ) -> dict[str, typing.Any]:
        # Deferred import to avoid crashing QGis when plugin is not loaded correctly. Users have to
        # install the required packages first.
        try:
            import hydromt_wflow  # noqa: F401
        except ImportError:
            feedback.reportError("Failed to import required libraries. Please run installer (Plugins->WFlow->Configuration)")
            return {}
        
        # Get the base path of the updated wflow model
        base_path = Path(parameters[self.TARGET])
        input_path = Path(parameters[self.INPUT])
        base_name = parameters[self.BASE_NAME]

        # Create a CSV file with the gauges
        # - load data from the vector layer
        gauge_vector = self.parameterAsVectorLayer(parameters, self.GAUGE_VECTOR, context)

        with wflow_model(
            feedback=feedback,
            input_path=input_path,
            log_file=base_path / "logging.log"
        ) as model:
            gauges_file = path_from_feature_layer(gauge_vector.source())
            # Add guages to model
            model.setup_gauges(
                gauges_fn=gauges_file,
                snap_to_river=self.parameterAsBool(parameters, self.SNAP_TO_RIVER, context),
                derive_subcatch=self.parameterAsBool(parameters, self.DERIVE_SUBCATCHMENTS, context),
                basename=base_name
            )

            # set root and write updated model
            model.root.set(path=base_path, mode="w")
            model.write()

        return {}
