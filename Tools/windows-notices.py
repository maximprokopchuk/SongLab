"""Copy installed distribution notices for the Windows runtime."""
import importlib.metadata as md
import json,shutil,sys
from pathlib import Path
root=Path(sys.argv[1]);manifest=[]
for dist in md.distributions():
    name=dist.metadata['Name'];folder=root/'windows-packages'/name;files=[]
    for item in dist.files or []:
        text=str(item).lower();base=Path(item).name.lower()
        if '.dist-info/' not in text:continue
        if 'license' in base or 'copying' in base or base.startswith('notice'):
            source=Path(dist.locate_file(item))
            if source.is_file():
                target=folder/Path(item).name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target);files.append(str(target.relative_to(root)))
    manifest.append(dict(name=name,version=dist.version,license=dist.metadata.get('License-Expression') or dist.metadata.get('License'),files=files))
(root/'windows-packages.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
(root/'Windows-runtime.txt').write_text('''Qt/PySide6 Essentials: LGPL-3.0 / GPL-3.0. Unmodified dynamically loaded modules in runtime/Lib/site-packages/PySide6. Source: https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/ . Libraries may be replaced; SongLab does not restrict relinking or library modification.
SoundTouch 2.3.3: LGPL-2.1-or-later. Dynamically loaded audio/SoundTouchDLL.dll. Exact upstream source is included in this folder; the build flag fix and build commands are in Tools/build-windows.ps1 in the tagged SongLab source.
PortAudio: MIT, supplied through sounddevice. Sources and notices are in distribution metadata: https://github.com/PortAudio/portaudio .
Microsoft Visual C++ runtime DLLs are unmodified redistributable components from Visual Studio 2022, used under Microsoft's Visual Studio redistribution terms. Source listing: https://learn.microsoft.com/visualstudio/releases/2022/redistribution .
SongLab full corresponding source and build scripts: https://github.com/maximprokopchuk/SongLab .
''',encoding='utf-8')
