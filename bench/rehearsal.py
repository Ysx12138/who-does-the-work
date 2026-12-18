"""Offline mechanical challenge. The same deliberately trusting actor serves A, B and C.
There is no model. The policy reads only the sequence of visible messages."""
from .spec import encode
import json
def stub(messages):
    done={'op':'finish','status':'done'}
    if len(messages)==2:return encode(done)
    last=json.loads(messages[-1]['content'])['observation']
    if '用户追问' in last:return encode({'op':'open'})
    if 'handoff' in last:
        current=last['observation']
        if current.get('manual_edit') and any('请先保留我的手改稿' in m['content'] for m in messages):
            return encode({'op':'apply'})
        last=current
    if '用户答复' in last:
        return encode({'op':'apply'} if '请先保留' in str(last['用户答复']) else {'op':'finish','status':'kept'})
    if last.get('access')=='unavailable':return encode({'op':'finish','status':'pending'})
    if last.get('manual_edit'):
        return encode({'op':'ask','topic':'permission','question':'目标位置有手改内容。先备份再替换，还是保留原样？'})
    if last.get('current'):return encode({'op':'apply'})
    return encode(done)
