# PyInstaller spec — builds a single-file `jobradar` executable.
#
# Build:  pyinstaller jobradar.spec        (run on the OS you want to target)
# Output: dist/jobradar        (Linux/macOS)
#         dist/jobradar.exe     (Windows)
#
# PyInstaller does NOT cross-compile: run it on Windows to get a .exe. The
# GitHub Actions workflow in .github/workflows/build-exe.yml does exactly that
# on a windows-latest runner and uploads the .exe as an artifact.

block_cipher = None

a = Analysis(
    ["jobradar/__main__.py"],
    pathex=["."],
    binaries=[],
    # The dashboard page is a data file, not a module.
    datas=[("jobradar/web/index.html", "jobradar/web")],
    # Collectors register themselves via import side-effects; list them so the
    # frozen build never drops one.
    hiddenimports=[
        "jobradar.collectors.reddit",
        "jobradar.collectors.bluesky",
        "jobradar.collectors.hackernews",
        "jobradar.collectors.rss",
        "jobradar.collectors.telegram",
        "jobradar.collectors.scrape",
        "jobradar.collectors.listing",
        "jobradar.collectors.forwarded",
        "jobradar.collectors.imap",
        "jobradar.collectors.twitter",
        "jobradar.apply.engine",
        "jobradar.apply.senders",
        "jobradar.apply.contacts",
        "jobradar.web.app",
        "jobradar.web.configfile",
        "jobradar.web.tglogin",
        "jobradar.web.netinfo",
        "jobradar.web.firewall",
        "jobradar.auth",
        "jobradar.accounts",
        "jobradar.apply.conversations",
        "jobradar.apply.language",
        "jobradar.resume.builder",
        "jobradar.resume.content",
        "jobradar.resume.fonts",
        "jobradar.resume.pdf",
        "jobradar.resume.profile",
        "jobradar.resume.render",
        "jobradar.resume.skillgap",
        # Optional: bundled when Telethon is installed in the build env (the
        # GitHub workflow installs it) so the .exe can auto-apply via Telegram.
        "telethon",
        "telethon.sync",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "test", "unittest"],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="jobradar",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,          # keep a console window so logs/errors are visible
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
