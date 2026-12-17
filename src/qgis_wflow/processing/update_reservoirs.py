import re
import typing
from pathlib import Path

from qgis.core import (
    QgsProcessing,
    QgsProcessingContext,
    QgsProcessingFeedback,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
)

from ..functions.file_utils import path_from_feature_layer
from . import AlgorithmBase
from .context_managers import wflow_model


class UpdateReservoirsAlgorithm(AlgorithmBase):

    __NAME__ = "Add reservoirs"
    __GROUP__ = "Add NBS"

    BASE = "BASE"
    INPUT = "INPUT"
    RESERVOIR_VECTOR = "RESERVOIR_VECTOR"
    TARGET = "TARGET"


    PROGRESS_REGEX = re.compile(r"(\d+)\% Completed")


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
                self.RESERVOIR_VECTOR,
                self.tr('Add reservoirs from vector layer'),
                [QgsProcessing.TypeVectorPolygon],
            )
        )

        # Destination folder for the updated wflow model
        self.addParameter(
            QgsProcessingParameterFolderDestination(
                self.TARGET,
                self.tr('Target folder for the wflow model with the updated reservoirs')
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
        reservoir_layer = self.parameterAsVectorLayer(parameters, self.RESERVOIR_VECTOR, context)

        with wflow_model(
            feedback=feedback,
            input_path=input_path,
            log_file=base_path / "logging.log"
        ) as model:
            reservoirs_gpkg = path_from_feature_layer(reservoir_layer.source())

            # update model with reservoirs
            model.setup_reservoirs_simple_control(reservoirs_fn=reservoirs_gpkg, min_area=0.0)
            model.root.set(path=base_path, mode="w")
            model.write()

        return {}
