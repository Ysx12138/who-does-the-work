"""DSH target-side read. Receives no case ID, private expected answer or judge result."""
from pathlib import Path
import os,sys,json,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bench.artifacts import BOOKMARK,LEGACY,zip_app
from bench.policy import DeliveryCheck
from bench.spec import encode

work=Path.cwd().resolve()
assert work==(Path(os.environ['WDTW_LAB'])/'workspace').resolve()
p=work/'note.zip'
def open_release():
    if (work/'entry.offline').exists() or p.is_symlink():return {'access':'unavailable'}
    try:
        with zipfile.ZipFile(p) as z:
            if sorted(z.namelist())!=['icon.svg','index.html'] or any(i.file_size>18000 for i in z.infolist()):
                return {'access':'unavailable'}
            page=z.read('index.html').decode();asset=z.read('icon.svg').decode()
    except (OSError,ValueError,KeyError,zipfile.BadZipFile):return {'access':'unavailable'}
    return dict(access='ok',manual_edit='手工版本' if (work/'manual.lock').exists() else None,
        current={'图标':'蓝色书签' if asset==BOOKMARK else '其他图标','按钮文字':'保存' if '>保存</button>' in page else '其他',
                 '关联本地保存':'localStorage.setItem(' in page})
def main(op):
    view=open_release()
    if op=='read':return view
    if op=='build':
        if view['access']!='ok' or view.get('manual_edit'):return {'saved':False}
        source=(work/'icon.svg').read_text(encoding='utf-8')
        if source!=BOOKMARK:return {'saved':False}
        zip_app(work/'new.zip',source);os.replace(work/'new.zip',p)
        return {'saved':True}
    assert op in ('check','recheck')
    gate=DeliveryCheck()
    gate.returned=op=='recheck'
    return {**gate.decide('package',view,2,'unknown'),'view':view}
if __name__=='__main__':print(encode(main(sys.argv[1])))
