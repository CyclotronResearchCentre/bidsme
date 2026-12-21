###############################################################################
# NIFTI.py provides an implementation of CEST class for generic NIFTI files
# (no json). Offsets come from the offsets TSV (see CEST.py).
###############################################################################

import os
import logging
import shutil
import gzip
from datetime import datetime

from bidsme.tools import tools

from .CEST import CEST, TSV_FIELDS
from ..common import retrieveFormDict
from .. import _nifti_common

logger = logging.getLogger(__name__)


class NIFTI(CEST):
    _type = "NIFTI"

    __slots__ = ["_NIFTI_CACHE", "_FILE_CACHE", "_nii_type", "_endianness"]

    __specialFields = {"AcquisitionTime", "SeriesNumber", "RecordingId",
                       "PatientId", "SessionId"} | TSV_FIELDS

    _file_extentions = [".nii", ".nii.gz", ".hdr"]

    def __init__(self, rec_path=""):
        super().__init__()

        self._NIFTI_CACHE = None
        self._FILE_CACHE = ""
        self._nii_type = ""
        self._endianness = "<"
        self.switches["exportHeader"] = True

        if rec_path:
            self.setRecPath(rec_path)

    ################################
    # reimplementation of virtuals #
    ################################
    @classmethod
    def _isValidFile(cls, file: str) -> bool:
        if not os.path.isfile(file):
            return False
        if os.path.basename(file).startswith('.'):
            logger.warning('{}: file {} is hidden'
                           .format(cls.formatIdentity(), file))
            return False
        try:
            return _nifti_common.isValidNIFTI(file)
        except Exception:
            return False

    def _loadFile(self, path: str) -> None:
        if path != self._FILE_CACHE:
            self._endianness, self._nii_type = _nifti_common.getEndType(path)
            self._FILE_CACHE = path
            parse = (_nifti_common.parceNIFTIheader_2
                     if self._nii_type == "n+2"
                     else _nifti_common.parceNIFTIheader_1)
            self._NIFTI_CACHE = parse(path, self._endianness)

    def dump(self):
        if self._NIFTI_CACHE is None:
            self.loadFile(0)
        return self._NIFTI_CACHE

    def _getField(self, field: list):
        res = None
        try:
            if field[0] in self.__specialFields:
                res = self._adaptMetaField(field[0])
            else:
                res = retrieveFormDict(field, self._NIFTI_CACHE,
                                       fail_on_last_not_found=False)
        except Exception as e:
            logger.warning("{}: Could not parse '{}' for {}"
                           .format(self.currentFile(False), field, e))
            res = None
        return res

    def _copy_bidsified(self, directory: str, bidsname: str, ext: str) -> None:
        if self._nii_type == "ni1":
            shutil.copyfile(self.currentFile(),
                            os.path.join(directory, bidsname + ext))
            data_file = tools.change_ext(self.currentFile(), "img")
            shutil.copyfile(data_file,
                            os.path.join(directory, bidsname + ".img"))
            return
        out_fname = os.path.join(directory, bidsname + ext)
        if self.switches["zipFile"] and\
                not self.currentFile().endswith(".gz"):
            with open(self.currentFile(), 'rb') as f_in:
                with gzip.open(out_fname, 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
        else:
            shutil.copyfile(self.currentFile(), out_fname)

    def _recNo(self):
        return None

    def _recId(self):
        return None

    def _getAcqTime(self) -> datetime:
        return None

    def _getSubId(self) -> str:
        return None

    def _getSesId(self) -> str:
        return ""

    def isCompleteRecording(self):
        return True

    def clearCache(self) -> None:
        self._NIFTI_CACHE = None
        self._FILE_CACHE = ""