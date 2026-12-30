###############################################################################
# CEST.py provides the base class for Chemical Exchange Saturation Transfer
# recordings. All CEST classes should inherit from this class.
# Saturation offsets are read from a TSV table (one row per offset) and
# mapped to files by their position in the recording (offset-major:
# offset1-echo1, offset1-echo2, offset2-echo1, ...).
###############################################################################


import os
import csv
import shutil
import logging

from ..base import baseModule

logger = logging.getLogger(__name__)

# Fields resolved from the offsets table instead of the file header
TSV_FIELDS = {"OffsetFrequency", "OffsetFrequencyUnits", "EchoNumber"}


class CEST(baseModule):
    _module = "CEST"
    # WARNING CEST is not (yet) a BIDS schema datatype: schema_mod points to mri
    _schema_mod = "cest"
    _schema_data_types = ["cest"]

    OFFSET_TSV_NAMES = ("offsets.tsv", "cest_offsets.tsv")
    OFFSET_TSV_DEPTH = 3          # parent folders searched above recPath
    DEFAULT_UNITS = "ppm"
    N_ECHOES = 2                  # consecutive files per offset
    COPY_TSV = False              # copy the table next to bidsified data

    def __init__(self):
        super().__init__()
        self._offsets_tsv = None
        self._offsets_cache = None

    ########################
    # Offsets table        #
    ########################
    def _findOffsetTable(self):
        env = os.environ.get("BIDSME_CEST_OFFSETS")
        if env and os.path.isfile(env):
            return os.path.abspath(env)
        folder = os.path.abspath(self._recPath)
        for _ in range(self.OFFSET_TSV_DEPTH + 1):
            for name in self.OFFSET_TSV_NAMES:
                cand = os.path.join(folder, name)
                if os.path.isfile(cand):
                    return cand
            parent = os.path.dirname(folder)
            if parent == folder:
                break
            folder = parent
        return None

    def _loadOffsets(self):
        path = self._findOffsetTable()
        if self._offsets_cache is not None and path == self._offsets_tsv:
            return self._offsets_cache

        self._offsets_tsv = path
        rows = []
        if path:
            with open(path, newline="", encoding="utf-8") as f:
                data = [r for r in csv.reader(f, delimiter="\t") if r]
            if data:
                col, ucol = 0, None
                try:
                    float(data[0][0])             # no header line
                except (ValueError, IndexError):
                    header = [h.strip().lower() for h in data[0]]
                    data = data[1:]
                    for key in ("offsetfrequency", "offset"):
                        if key in header:
                            col = header.index(key)
                            break
                    for key in ("offsetfrequencyunits", "units", "unit"):
                        if key in header:
                            ucol = header.index(key)
                            break
                for r in data:
                    if len(r) <= col:
                        continue
                    try:
                        value = float(r[col])
                    except ValueError:
                        logger.warning("{}: cannot parse offset value '{}'"
                                       .format(path, r[col]))
                        continue
                    unit = (r[ucol].strip()
                            if ucol is not None and len(r) > ucol else "")
                    rows.append((value, unit or self.DEFAULT_UNITS))
        else:
            logger.warning("{}: no offsets TSV found"
                           .format(self.recIdentity()))
        self._offsets_cache = rows
        return rows

    ########################################
    # file -> (offset index, echo number)  #
    ########################################
    def _volumeIndex(self):
        """0-based rank of the current volume in the recording
        (offset-major: offset 1 echo 1, offset 1 echo 2, offset 2 ...)."""
        try:
            return self.index
        except Exception:
            return None

    def _offsetIndex(self):
        vol = self._volumeIndex()
        if vol is None:
            return None
        return vol // self.N_ECHOES

    def _echoNumber(self):
        vol = self._volumeIndex()
        if vol is None:
            return None
        return vol % self.N_ECHOES + 1

    def _adaptMetaField(self, name):
        if name == "EchoNumber":
            return self._echoNumber()
        if name not in ("OffsetFrequency", "OffsetFrequencyUnits"):
            return None
        rows = self._loadOffsets()
        i = self._offsetIndex()
        if i is None or i >= len(rows):
            if rows:
                logger.warning("{}: offset index {} outside table ({} rows)"
                               .format(self.currentFile(False), i, len(rows)))
            return None
        value, unit = rows[i]
        return value if name == "OffsetFrequency" else unit
    
    def getCharecteristic(self, field):
        if field == "custom:echo":
            return str(self._echoNumber() or "")
        if field == "custom:offset":
            oi = self._offsetIndex()
            return "{:02d}".format(oi + 1) if oi is not None else ""
        return super().getCharecteristic(field)

    ########################################
    # Optional copy of the table           #
    ########################################
    def _copy_bidsified(self, directory: str, bidsname: str,
                        ext: str) -> None:
        super()._copy_bidsified(directory, bidsname, ext)
        if self.COPY_TSV and self._offsets_tsv:
            shutil.copyfile(self._offsets_tsv,
                            os.path.join(directory, bidsname + ".tsv"))