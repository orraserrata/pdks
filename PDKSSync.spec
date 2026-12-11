# -*- mode: python ; coding: utf-8 -*-
# PDKS Sync ajanı — hedef PC'de çalışır (Python gerekmez)

block_cipher = None

a = Analysis(
    ['agent_main.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'zk',
        'supabase',
        'postgrest',
        'httpx',
        'httpcore',
        'realtime',
        'storage3',
        'supafunc',
        'gotrue',
        'dotenv',
        'src.sync',
        'src.sync_logging',
        'src.app_paths',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PDKSSync',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PDKSSync',
)
