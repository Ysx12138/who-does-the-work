const z=require('node:zlib'),fs=require('node:fs')
const data=fs.readFileSync(process.argv[2])
let i=0
while(i<data.length){
 const end=data.indexOf(Buffer.from('28b52ffd','hex'),i+4)
 const frame=data.subarray(i,end<0?data.length:end)
 const lines=z.zstdDecompressSync(frame).toString().trim().split('\n')
 for(const line of lines){
  if(!line)continue
  const e=JSON.parse(line)
  if(e.type==='deliverables/presented')for(const f of e.data.files)console.log(require('node:path').basename(f.path))
 }
 if(end<0)break
 i=end
}
