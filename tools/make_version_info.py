from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from social_cropper.version import __version__

version = tuple(int(part) for part in __version__.split(".")) + (0,)
text = f'''# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={version}, prodvers={version}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [StringStruct('CompanyName', 'Uitgeverij Maring'), StringStruct('FileDescription', 'Social Cropper'), StringStruct('FileVersion', '{__version__}'), StringStruct('InternalName', 'SocialCropper'), StringStruct('OriginalFilename', 'SocialCropper.exe'), StringStruct('ProductName', 'Social Cropper'), StringStruct('ProductVersion', '{__version__}')])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
'''
Path(sys.argv[1]).write_text(text, encoding="utf-8")
