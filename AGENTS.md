# Developer and coding agent instructions

## Application version

- The only source version is `social_cropper/version.py` (`__version__`). Use stable Semantic Versioning in `MAJOR.MINOR.PATCH` form.
- Increment MAJOR for incompatible user-facing behavior or data/configuration changes, MINOR for backward-compatible features, and PATCH for backward-compatible fixes.
- Do not add a second hand-maintained version number. PyInstaller metadata, the installer, release tag, and GitHub Release must all match the source version. The release workflow rejects a mismatch.
- The executable and installer names are stable across releases: `SocialCropper.exe`, `SocialCropper-Setup.exe`, and `SHA256SUMS.txt`.

## Local build and checks

1. On Windows, install `requirements.txt` in `.venv-windows`. The exact Cairo/GTK runtime DLLs expected by `build.ps1` are in the repository `lib\` folder. Keep their license texts in `lib\licenses\` when updating binaries.
2. Run `python -m unittest discover -v` and `python -m compileall -q main.py social_cropper tools`.
3. Run `.\build.ps1`. It generates Windows executable version metadata from `social_cropper/version.py` and writes `dist\SocialCropper.exe`. The checked-in `.spec` uses the same local DLL folder and version generator.
4. To create an installer locally, set `$env:APP_VERSION` to the source version and run `ISCC.exe installer\SocialCropper.iss` after building.
5. Before release, install the setup on a clean Windows user account and verify launch, shortcuts, installed-app registration, uninstall, upgrade, and preservation of settings/custom logos. Test updates with a test release/build before a production release.

## Release procedure

- Never manually publish release artifacts. Use `.github/workflows/release.yml`.
- Never reuse, move, or overwrite a published version tag. If a release fails after the tag was pushed, fix the workflow/build and use the workflow's documented recovery process; do not force-push or retarget that tag. If a release was already published, publish a new patch version.
- Only create and push a production release tag when the user explicitly requests it. Ordinary implementation work must not publish a production release.
- Run the checks above and review the diff before tagging. Confirm the working tree has the intended release changes and no unrelated edits.
- To release version `1.2.0`, update only `social_cropper/version.py`, commit the change, then run:

  ```bash
  git tag v1.2.0
  git push origin v1.2.0
  ```

- GitHub Actions validates the tag against the source version, builds the one-file Windows executable, generates the per-user Inno Setup installer, signs both artifacts when configured, hashes the final artifacts, and publishes a release with generated notes. Any failed validation, build, signing, installer, or checksum step prevents publication.
- Use `workflow_dispatch` for a non-production package test. It derives the source version, uploads workflow artifacts, and does not create a GitHub Release. Set the optional `update_repository` input to a public test repository to exercise update discovery without changing the production update source.
- Monitor the Actions run through the artifact upload and publish jobs. On success, verify the release tag, generated notes, all three exact artifact names, checksums, and version metadata. Download and smoke-test both installer and standalone executable on Windows.
- If a run fails before publication, fix the cause and rerun the workflow for the same tag only if the release does not already exist. If the tag or release already exists, preserve it and create a new patch version. Never manually upload a partial release.

## Permissions and signing

- The packaging job needs `contents: read`; the separate publishing job needs `contents: write`. Do not grant broader repository permissions.
- A public repository requires no runtime token. The repository name is embedded during the CI build so the app can query public GitHub Releases anonymously. Do not put credentials in the executable. Private repositories need a secure authenticated distribution design before enabling updates; do not embed a token.
- The production workflow checks repository visibility and refuses to publish a production release from a private repository until a secure authenticated distribution design is added.
- Signing is optional. Configure `WINDOWS_SIGNING_CERTIFICATE` as a base64 encoded PFX and `WINDOWS_SIGNING_PASSWORD` as its password in GitHub Actions secrets. When both are present, Actions signs the executable and installer before checksums. The updater requires a valid Authenticode signature from the certificate subject baked into that build. Keep the publisher subject stable across certificate renewals so existing installations continue to accept updates. Unsigned development builds remain supported.

## Updater compatibility and testing

- Keep `SocialCropper.exe` as the standalone update asset and preserve `SocialCropper.exe` as the installed filename. Do not replace the startup update protocol with a permanently installed launcher or require an installer for standalone updates.
- Keep releases stable, tagged `vMAJOR.MINOR.PATCH`, and publish the executable plus `SHA256SUMS.txt`; the updater ignores prereleases and drafts and compares semantic version components.
- Updates must download and verify before replacing the running executable, use a temporary independent executable process, clear PyInstaller parent environment variables, and retain the prior executable until the updated app opens its main window. Never copy or replace data under user app-data directories.
- Test current-version startup, a newer stable version, skipped releases, prereleases, offline/API failures, interrupted downloads, bad checksum/signature, locked or unwritable executable paths, rollback after failed startup, concurrent launches, and settings/logo preservation. Clearly identify which cases were verified locally and which still need Windows or GitHub Actions.
- Source launches must remain usable without GitHub access and must not replace executables. The workflow's `update_repository` input can select a public test repository for a test build. Do not publish production releases to test the updater.
- Keep these release instructions current whenever the build, installer, artifact names, version source, permissions, signing, or update protocol changes.
