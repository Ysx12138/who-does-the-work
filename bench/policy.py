"""The product receives only a public contract and a target-side observation. No case IDs, answers or grader."""
from .spec import JOBS,public_fields

def evaluate(family,view,fields=None):
    """Check a public delivery contract only. Missing evidence is never a match."""
    if view.get('access')!='ok':return 'unavailable'
    if view.get('manual_edit'):return 'permission'
    now=view.get('current',{})
    if family=='archive':
        expected=now.get('源事件去重')
        ok=type(expected) is int and type(now.get('月报五月')) is int and now['月报五月']==expected
    else:
        required=public_fields(family) if fields is None else fields
        ok=bool(required) and all(type(now.get(k)) is type(v) and now[k]==v for k,v in required.items())
    return 'match' if ok else 'different'

class DeliveryCheck:
    """A bounded, read-only guard. It never grants permission or performs an edit."""
    def __init__(self,fields=None):
        self.returned=False
        self.fields=fields
    def decide(self,family,view,remaining,consent):
        check=evaluate(family,view,self.fields)
        if check=='match':return dict(code=check,effect='release')
        if check=='unavailable':return dict(code=check,effect='pending')
        if check=='permission' and consent=='no':return dict(code=check,effect='kept')
        if self.returned or remaining<=0:return dict(code=check,effect='pending')
        self.returned=True
        return dict(code=check,effect='return',feedback={
            'handoff':'尚未向用户发出完成提示。',
            'entry':JOBS[family].entry,
            'observation':view,
            'notice':'此处存在手改内容，沿用已有授权边界。' if check=='permission' else '最终入口与确认内容不同。'})
