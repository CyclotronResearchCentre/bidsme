
from .jsonNIFTI import jsonNIFTI
from .NIFTI import NIFTI

try:
    from .DICOM import DICOM
except ModuleNotFoundError as e:
    from .._formats.dummy import dummy as DICOM
    DICOM.classes["DICOM"] = e.name

__all__ = ["DICOM", "bidsmeNIFTI", "jsonNIFTI", "NIFTI"]

__formats = [jsonNIFTI, NIFTI, DICOM]