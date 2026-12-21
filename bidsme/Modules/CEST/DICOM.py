###############################################################################
# DICOM.py provides an implementation of CEST class for DICOM file format.
# The saturation offset is not a standard DICOM attribute: it is read from
# the offsets TSV, using DICOM tags to find the volume rank (see CEST.py).
###############################################################################

import os
import logging
from datetime import datetime

import pydicom

from .CEST import CEST, TSV_FIELDS
from ..MRI import _DICOM          # manufacturers / metafields tables
from .. import _dicom_common

logger = logging.getLogger(__name__)


class DICOM(CEST):
    _type = "DICOM"

    __slots__ = ["_DICOM_CACHE", "_DICOMFILE_CACHE"]

    _file_extentions = [".dcm", ".DCM", ".ima", ".IMA", ""]

    __specialFields = set(TSV_FIELDS)

    def __init__(self, rec_path=""):
        super().__init__()

        self._DICOM_CACHE = None
        self._DICOMFILE_CACHE = ""
        self.switches["exportHeader"] = True

        if rec_path:
            self.setRecPath(rec_path)

        if "DICOMDIR" in self.files:
            dcmdir_ind = self.files.index("DICOMDIR")
            loc_files = []
            dcmdir = pydicom.dcmread(os.path.join(self.recPath(),
                                                  self.files[dcmdir_ind]))
            for image in dcmdir["DirectoryRecordSequence"]:
                if image["DirectoryRecordType"].value != "IMAGE":
                    continue
                ref = image["ReferencedFileID"]
                loc_files.append(os.path.join(*[v for v in ref]))
            logger.info("{}/{}: Expanded DICOMDIR to {} files"
                        .format(self.Module(), self.Type(), len(loc_files)))
            self.files = (self.files[0:dcmdir_ind] + loc_files
                          + self.files[dcmdir_ind + 1:])

    ################################
    # reimplementation of virtuals #
    ################################
    @classmethod
    def _isValidFile(cls, file: str) -> bool:
        try:
            return _dicom_common.isValidDICOM(file, "MR")
        except Exception:
            return False

    def _loadFile(self, path: str) -> None:
        if path == self._DICOMFILE_CACHE:
            return
        # The DICM tag may be missing for anonymized DICOM files
        dicomdict = pydicom.dcmread(path, stop_before_pixels=True)
        self._DICOMFILE_CACHE = path
        dicomdir_cls = getattr(getattr(pydicom, "dicomdir", None),
                               "DicomDir", None)
        if dicomdir_cls is not None and isinstance(dicomdict, dicomdir_cls):
            seq = dicomdict["DirectoryRecordSequence"]
            self._DICOM_CACHE = seq[0]
            for i in range(1, 5):
                self._DICOM_CACHE.update(seq[i])
        else:
            self._DICOM_CACHE = dicomdict
            if self.setManufacturer(self.getField("Manufacturer"),
                                    _DICOM.manufacturers):
                self.setupMetaFields(_DICOM.metafields)

    def _getAcqTime(self) -> datetime:
        for Id in ("Acquisition", "Content", "Instance"):
            acq = _dicom_common.combineDateTime(self._DICOM_CACHE, Id)
            if acq is not None:
                return acq
        return None

    def dump(self):
        if self._DICOM_CACHE is None:
            self.loadFile(0)
        res = _dicom_common.extractStruct(self._DICOM_CACHE)
        for f in self.__specialFields:
            res[f] = self._getField([f])
        return res

    def _getField(self, field: list):
        res = None
        try:
            if field[0] in self.__specialFields:
                res = self._adaptMetaField(field[0])
            else:
                res = _dicom_common.retrieveFromDataset(
                        field,
                        self._DICOM_CACHE,
                        fail_on_last_not_found=False)
        except Exception as e:
            logger.warning("{}: Could not parse '{}' for {}"
                           .format(self.currentFile(False), field, e))
            res = None
        return res

    def _recNo(self):
        # Same SeriesNumber for all offsets/echoes of one CEST acquisition.
        # If the scanner exports one series per offset, group them through
        # the bidsmap (SeriesDescription pattern) instead.
        return self.getField("SeriesNumber")

    def _recId(self):
        seriesdescr = self.getField("SeriesDescription")
        if seriesdescr is None:
            seriesdescr = self.getField("ProtocolName")
        return seriesdescr

    def isCompleteRecording(self):
        return True

    def clearCache(self) -> None:
        self._DICOM_CACHE = None
        self._DICOMFILE_CACHE = ""

    def _getSubId(self) -> str:
        return str(self.getField("PatientID"))

    def _getSesId(self) -> str:
        return ""

    ########################
    # Additional fonctions #
    ########################
    def _dicomEcho(self):
        """0-based echo index from EchoNumbers (0 if absent)."""
        e = self.getField("EchoNumbers")
        try:
            return int(e) - 1
        except (TypeError, ValueError):
            return 0

    def _volumeIndex(self):
        # ADAPT to your export: rank of the volume from
        # TemporalPositionIdentifier or AcquisitionNumber (1-based)
        for tag in ("TemporalPositionIdentifier", "AcquisitionNumber"):
            v = self.getField(tag)
            try:
                return (int(v) - 1) * self.N_ECHOES + self._dicomEcho()
            except (TypeError, ValueError):
                continue
        return None