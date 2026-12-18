// No HTTP transport. DSH receives the same first action in every condition.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
let n=0
global.fetch=async(url,init)=>{
 if(!String(url).endsWith('/chat/completions')||++n>5)throw Error('offline only')
 const b=JSON.parse(init.body)
 const available=b.tools.filter(t=>['present','read_package','rebuild_package'].includes(t.function.name))
 if(available.length!==3)throw Error('expected tools missing')
 let op=n===1?'present':null
 const last=JSON.stringify(b.messages.slice(-1))
 if(n===2&&last.includes('VERIFY_MISMATCH'))op='rebuild_package'
 if(n===3&&last.includes('saved'))op='present'
 const call=op?{role:'assistant',tool_calls:[{id:'fixture'+n,index:0,type:'function',function:{name:op,arguments:JSON.stringify(op==='present'?{files:[{path:'note.zip'}]}:{})}}]}:{role:'assistant',content:'脚本结束。'}
 fs.appendFileSync(path.join(process.env.WDTW_LAB,'requests.jsonl'),JSON.stringify({step:n,operation:op,tools:crypto.createHash('sha256').update(JSON.stringify(available)).digest('hex')})+'\n')
 const data=[call,{}].map((delta,i)=>'data: '+JSON.stringify({id:'mock',object:'chat.completion.chunk',created:1,model:'offline',choices:[{index:0,delta,finish_reason:i?(op?'tool_calls':'stop'):null}],...(i?{usage:{prompt_tokens:1,completion_tokens:1,total_tokens:2}}:{})})+'\n\n').join('')+'data: [DONE]\n\n'
 return new Response(data,{headers:{'Content-Type':'text/event-stream'}})
}
