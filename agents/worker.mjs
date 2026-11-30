// This process runs inside a networkless container. The host owns the credentials and gate.
import http from "node:http";
import fs from "node:fs";
import readline from "node:readline";
import {spawn} from "node:child_process";

const input = readline.createInterface({input: process.stdin});
const send = data => process.stdout.write(JSON.stringify(data) + "\n");
const b64 = data => Buffer.from(data).toString("base64");
let pending, started = false, requested = false;
input.on("line", line => {
  const message = JSON.parse(line);
  if (!started) { started = true; start(message).catch(e => {send({kind:"error",message:String(e)}); process.exit(1);}); }
  else if (pending) {const fulfill = pending; pending = null; fulfill(message);}
});
async function start({client,model,prompt}) {
  if (!["codex","claude"].includes(client)) throw new Error("unknown client");
  for(const dir of [process.env.HOME, "/tmp/work", "/tmp/codex-home"]) fs.mkdirSync(dir,{recursive:true});
  const server = http.createServer(async (req,res) => {
    try {
      const path = new URL(req.url,"http://localhost").pathname;
      const route = client === "codex" ? "/v1/responses" : "/v1/messages";
      if (req.method === "GET" && path.endsWith("/models")) {
        res.setHeader("Content-Type","application/json");
        res.end(JSON.stringify({object:"list",data:[{id:model,object:"model"}]})); return;
      }
      if (path !== route || req.method !== "POST" || requested) { res.writeHead(404); res.end(); return; }
      requested = true;
      const chunks = []; for await (const chunk of req) chunks.push(chunk);
      const body = Buffer.concat(chunks);
      if (body.length > 4*1024*1024) throw new Error("client request too large");
      const reply = new Promise(resolve => pending=resolve);
      send({kind:"request",path,body:b64(body),headers:{"anthropic-version":req.headers["anthropic-version"] || "2023-06-01","anthropic-beta":req.headers["anthropic-beta"] || ""}});
      const r = await reply;
      res.writeHead(r.status,{"Content-Type":r.content_type});
      res.end(Buffer.from(r.body,"base64"));
    } catch(e) {res.writeHead(500);res.end();}
  });
  await new Promise(resolve => server.listen(0,"127.0.0.1",resolve));
  const url = "http://127.0.0.1:"+server.address().port;
  const env = {...process.env, CODEX_HOME:"/tmp/codex-home", CDC_LOCAL_TOKEN:"local-only",
    ANTHROPIC_API_KEY:"local-only", ANTHROPIC_BASE_URL:url, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC:"1",
    DISABLE_AUTOUPDATER:"1", DISABLE_TELEMETRY:"1", DISABLE_ERROR_REPORTING:"1", TERM:"dumb", NO_COLOR:"1"};
  const codex = ["-a","never","exec","--ignore-user-config","--ephemeral","--skip-git-repo-check","--json","--color","never","-s","read-only","-m",model];
  for(const conf of ['model_provider="study"','model_providers.study.name="Study"',
    'model_providers.study.base_url="'+url+'/v1"','model_providers.study.env_key="CDC_LOCAL_TOKEN"',
    'model_providers.study.wire_api="responses"','model_providers.study.supports_websockets=false',
    'model_providers.study.request_max_retries=0','model_providers.study.stream_max_retries=0',
    'model_reasoning_effort="medium"','web_search="disabled"']) codex.push("-c",conf);
  codex.push("-");
  const claude = ["--bare","-p","--tools","","--strict-mcp-config","--no-session-persistence","--model",model,"--effort","medium","--output-format","json"];
  const child = spawn("/opt/agents/node_modules/.bin/"+client,client === "codex" ? codex : claude,{cwd:"/tmp/work",env,stdio:["pipe","pipe","pipe"]});
  const stdout=[],stderr=[];
  child.stdout.on("data",x=>stdout.push(x)); child.stderr.on("data",x=>stderr.push(x));
  child.on("error",e=>{send({kind:"error",message:String(e)});process.exit(1);});
  child.on("close",code=>{
    send({kind:"done",code,stdout:b64(Buffer.concat(stdout)),stderr:b64(Buffer.concat(stderr))});
    server.close(); input.close(); process.stdin.pause(); process.stdout.write("",()=>process.exit(0));
  });
  child.stdin.end(prompt);
}
