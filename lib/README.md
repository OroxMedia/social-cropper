# Windows runtime DLLs

`build.ps1` reads its Cairo/GTK runtime DLLs from this folder. The 64-bit DLL
files here are the same runtime files used by the existing Windows build and
were copied from its `C:\gtk\bin` dependency directory. The release workflow
packages this checked-in set so local and automated builds use the same inputs.
`main.py` also uses this folder when running from source on Windows, and falls
back to `C:\gtk\bin` for existing developer setups.

Do not commit a partial DLL set. License texts available from the source runtime
are preserved in `licenses/`, including the FreeType copyright notice from the
installed system package; confirm component versions and any additional
redistribution obligations before replacing or updating these binaries.
