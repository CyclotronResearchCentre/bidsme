###############################################################################
# jsonNIFTI.py provides an implementation of CEST class for Nifti files
# with a json sidecar. One file per offset/echo, each with its own json.
# Values missing from the json (OffsetFrequency, ...) fall back to the
# offsets TSV (see CEST.py).
###############################################################################


import os
import logging
import json
from datetime import datetime
from copy import copy

from bidsme.tools import tools

from .CEST import CEST, TSV_FIELDS
from ..common import retrieveFormDict

logger = logging.getLogger(__name__)

meta_shortcuts = {"ReceiveCoilName": "<RxCoil>",
                  "PulseSequenceType": "<SequenceName>",
                  "FlipAngle": "<ExcitationFlipAngle>",
                  "OffsetFrequency": "<OffsetFrequency>",
                  "OffsetFrequencyUnits": "<OffsetFrequencyUnits>",
                  "EchoNumber": "<EchoNumber>",
                  "SaturationPulseFlipAngle": "<SaturationPulseFlipAngle>",
                  "B1rms": "<B1rms>",
                  "PulseShape": "<PulseShape>"}


class jsonNIFTI(CEST):
    _type = "jsonNIFTI"

    __slots__ = ["_HEADER_CACHE", "_FILE_CACHE", "_header_file"]
    _file_extentions = [".nii", ".nii.gz"]

    def __init__(self, rec_path=""):
        super().__init__()

        self._HEADER_CACHE = None
        self._FILE_CACHE = ""
        self._header_file = ""

        if rec_path:
            self.setRecPath(rec_path)

    ################################
    # reimplementation of virtuals #
    ################################
    @classmethod
    def _isValidFile(cls, file: str) -> bool:
        if os.path.isfile(file):
            if os.path.basename(file).startswith('.'):
                logger.warning('{}: file {} is hidden'
                               .format(cls.formatIdentity(), file))
                return False
            header = tools.change_ext(file, "json")
            if os.path.isfile(header):
                return True
            try:
                with open(header, "r") as f:
                    d = json.load(f)
            except Exception:
                    return False
            name = str(d.get("ProtocolName", "")) + \
                    str(d.get("SeriesDescription", ""))
            return "cest" in name.lower()
        return False

    def _loadFile(self, path: str) -> None:
        if path != self._FILE_CACHE:
            header = tools.change_ext(path, "json")
            try:
                with open(header, "r") as f:
                    jsondict = json.load(f)
            except json.JSONDecodeError:
                logger.error("{}: corrupted header {}"
                             .format(self.formatIdentity(), header))
                raise
            self._FILE_CACHE = path
            self._HEADER_CACHE = jsondict
            self._header_file = header

            self.manufacturer = self._HEADER_CACHE.get("Manufacturer",
                                                       "Unknown")
            meta = {"Unknown": {}}
            meta[self.manufacturer] = copy(meta_shortcuts)
            meta[self.manufacturer].update({key: "<{}>".format(key)
                                            for key in self._HEADER_CACHE})
            self.setupMetaFields(meta)

    def dump(self):
        if self._HEADER_CACHE is None:
            self.loadFile(0)
        return self._HEADER_CACHE

    def _getAcqTime(self) -> datetime:
        return self.getField("AcquisitionTime")

    def _getField(self, field: list):
        res = None
        try:
            # 1) top-level fields
            res = retrieveFormDict(field, self._HEADER_CACHE,
                                   fail_on_last_not_found=False)
            # 2) fallback: fields nested in the acqpar entries
            if res is None:
                acqpar = self._HEADER_CACHE.get("acqpar")
                if isinstance(acqpar, list):
                    for entry in acqpar:
                        if not isinstance(entry, dict):
                            continue
                        res = retrieveFormDict(field, entry,
                                               fail_on_last_not_found=False)
                        if res is not None:
                            break
            # 3) CEST fields from the offsets table
            if res is None and field[0] in TSV_FIELDS:
                res = self._adaptMetaField(field[0])
        except Exception:
            logger.warning("{}: Could not parse '{}'"
                           .format(self.currentFile(False), field))
            res = None
        return res

    def _recNo(self):
        # All files (offsets x echoes) share the same series number
        return self.getField("SeriesNumber")

    def _recId(self):
        seriesdescr = self.getField("SeriesDescription")
        if seriesdescr is None:
            seriesdescr = self.getField("ProtocolName")
        return seriesdescr

    def isCompleteRecording(self):
        return True

    def _getSubId(self) -> str:
        return self.getField("PatientID", "")

    def _getSesId(self) -> str:
        return ""

    ########################
    # Additional fonctions #
    ########################
    def clearCache(self) -> None:
        self._HEADER_CACHE = None
        self._FILE_CACHE = ""