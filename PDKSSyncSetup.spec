# -*- mode: python ; coding: utf-8 -*-
# Kurulum sihirbazı — gömülü PDKSSync + nssm

import os

block_cipher = None
ROOT = os.path.abspath('.')

agent_dir = os.path.join(ROOT, 'dist', 'PDKSSync')
nssm = os.path.join(ROOT, 'tools', 'nssm.exe')

datas = []
if os.path.isdir(agent_dir):
    datas.append((agent_dir, 'PDKSSync'))
if os.path.isfile(nssm):
    datas.append((nssm, '.'))

a = Analysis(
    ['installer_main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['zk', 'supabase', 'httpx', 'numpy', 'pandas'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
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
    name='PDKSSyncSetup',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
