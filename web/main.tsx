import React, { FormEvent, useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, AppWindow, Bell, Braces, ChartNoAxesCombined, ChevronRight, CircleHelp, Database, Fingerprint, FlaskConical, GitBranch, HeartPulse, LayoutDashboard, List, LogOut, Menu, Moon, Network, RefreshCw, ScanLine, Settings, ShieldCheck, Siren, Sun, TriangleAlert } from 'lucide-react';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import './style.css';

type Row = Record<string, any>;
type Viewer = { name: string; role: string };
type Field = { key: string; label: string; options?: string[]; value?: string | number; type?: string; required?: boolean };
const nav = [
  ['Overview', LayoutDashboard], ['Interfaces', Network], ['Connected apps', AppWindow],
  ['Live transactions', Activity], ['HL7 messages', HeartPulse], ['FHIR API', Braces], ['DICOM & PACS', ScanLine],
  ['Failed transactions', TriangleAlert], ['Alerts', Bell], ['Incidents', Siren], ['Correlation', GitBranch],
  ['Performance', ChartNoAxesCombined], ['Data quality', ShieldCheck], ['Simulation', FlaskConical],
  ['Audit log', Fingerprint], ['Administration', Settings],
] as const;
const protocols: Record<string, string> = { 'HL7 messages': 'HL7', 'FHIR API': 'FHIR', 'DICOM & PACS': 'DICOM' };
const protocolColumns: Record<string, string[]> = { 'HL7 messages': ['control_id','ack','attempt'], 'FHIR API': ['resource','method','code','duration','response_bytes','outcome'], 'DICOM & PACS': ['modality','study_uid','calling_ae','called_ae','association','duration'] };
const eventPages = ['Live transactions', 'Failed transactions', 'Correlation', ...Object.keys(protocols)];
const scenarios = ['normal', 'ack_rejection', 'validation', 'timeout', '401', '403', '429', '500', '503', 'association', 'outage', 'slow', 'duplicate', 'retry', 'backlog', 'delayed', 'out_of_order', 'recovery'];
const severity = ['informational', 'warning', 'high', 'critical'];
const conditions = ['unavailable', 'connectivity', 'failure_rate', 'latency', 'queue', 'missing_ack', 'authorization', 'retries', 'inactive', 'stale'];
const stamp = (value: number | null) => value == null ? '—' : new Date(value * 1000).toLocaleString();
const clock = (value: number) => new Date(value * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const display = (value: unknown) => value == null ? '—' : typeof value === 'number' ? new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value) : String(value);
const labels: Record<string, string> = { status: 'Result', ts: 'Event time', checked: 'Last checked', last_ok: 'Last success', last_failure: 'Last failure', ack_by: 'Acknowledged by', resolved: 'Resolved at', mean_latency: 'Mean latency (ms)', last_probe_ms: 'Last probe (ms)', failure: 'Failure', total: 'Total', id: 'ID', ack_at: 'Acknowledged at', response_bytes: 'Response bytes', availability: 'Availability (%)', detection_seconds: 'Detection (s)', resolution_seconds: 'Resolution (s)' };
const format = (key: string) => labels[key] || key.replaceAll('_', ' ').replace(/^./, first => first.toUpperCase());
const originLabel = (value: string) => value === 'simulator' ? 'Synthetic' : 'Connector';
const timestamps = new Set(['ts','checked','last_ok','last_failure','started','ack_at','resolved','opened','ingested','snapshot_at']);
async function api<T = any>(path: string, method = 'GET', payload?: unknown): Promise<T> {
  const response = await fetch('/api/' + path, { method, headers: payload === undefined ? {} : { 'Content-Type': 'application/json' }, body: payload === undefined ? undefined : JSON.stringify(payload) });
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    if (response.status === 401 && path !== 'login' && path !== 'me') window.dispatchEvent(new Event('pulse-expired'));
    throw new Error(typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map(x => x.field + ' (' + x.type + ')').join(', ') : 'Request failed');
  }
  return response.json();
}
function Badge({ value }: { value: string }) { return <span className={'badge ' + value}><i />{originLabel(value) === 'Synthetic' || value === 'connector' ? originLabel(value) : value.replaceAll('_', ' ')}</span>; }
function Table({ rows, columns, actions }: { rows: Row[]; columns: string[]; actions?: (row: Row) => React.ReactNode }) {
  if (!rows.length) return <div className="empty"><Database size={22}/><span>No records in this view</span></div>;
  return <div className="table-wrap"><table><thead><tr>{columns.map(key => <th key={key}>{format(key)}</th>)}{actions && <th>Actions</th>}</tr></thead><tbody>
    {rows.map((row, index) => <tr key={row.id ?? row.name ?? row.kind ?? row.category ?? index}>{columns.map(key => <td key={key}>{['state', 'status', 'origin', 'severity'].includes(key) && row[key] ? <Badge value={String(row[key])}/> : timestamps.has(key) ? stamp(row[key]) : display(row[key])}</td>)}{actions && <td><div className="actions">{actions(row)}</div></td>}</tr>)}
  </tbody></table></div>;
}
function Form({ fields, submit, onSave }: { fields: Field[]; submit: string; onSave: (values: Row) => Promise<unknown> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setSaved(false);
    const entries = new FormData(event.currentTarget);
    try {
      await onSave(Object.fromEntries(fields.map(field => {
        const value = entries.get(field.key);
        return [field.key, field.type === 'number' ? Number(value) : field.type === 'checkbox' ? value !== null : value];
      }))); setSaved(true);
    } catch (issue) { setError(String((issue as Error).message)); } finally { setBusy(false); }
  }
  return <form className="form-grid" onSubmit={send}>{fields.map(field => <label key={field.key}>{field.label}{field.options ? <select name={field.key} defaultValue={field.value}>{field.options.map(item => <option key={item} value={item}>{item || 'Choose…'}</option>)}</select> : <input name={field.key} type={field.type || 'text'} defaultValue={field.type === 'checkbox' ? undefined : field.value} defaultChecked={field.type === 'checkbox' ? !!field.value : undefined} required={field.required ?? (field.type !== 'checkbox')} step="any"/>}</label>)}<div className="form-submit"><button className="primary" disabled={busy}>{busy ? 'Saving…' : submit}</button>{error && <span role="alert" className="error">{error}</span>}{saved && <span role="status">Saved</span>}</div></form>;
}
function Panel({ title, children, className = '' }: { title: string; children: React.ReactNode; className?: string }) {
  return <section className={'panel ' + className}><div className="panel-title"><h2>{title}</h2></div>{children}</section>;
}
function Chart({ title, data, keys, categorical = false }: { title: string; data: Row[]; keys: string[]; categorical?: boolean }) {
  const color = ['#187c73', '#d66362', '#4c80b7'];
  const ChartType = categorical ? BarChart : AreaChart;
  return <Panel title={title}>{data.length ? <div className="chart"><ResponsiveContainer width="100%" height="100%" minWidth={0}><ChartType data={data} margin={{ top: 12, right: 14, left: -6, bottom: 4 }}><CartesianGrid stroke="var(--line)" vertical={false}/><XAxis dataKey={categorical ? 'category' : 'time'} tickFormatter={categorical ? undefined : clock} minTickGap={24} tick={{ fontSize: 11 }} tickLine={false}/><YAxis tick={{ fontSize: 11 }} tickLine={false} width={42}/><Tooltip labelFormatter={categorical ? undefined : value => clock(Number(value))} contentStyle={{ background: 'var(--surface)', borderColor: 'var(--line)' }}/>{keys.map((key, index) => categorical ? <Bar key={key} dataKey={key} name={format(key)} fill={color[index]} radius={[4,4,0,0]} /> : <Area key={key} name={format(key)} dataKey={key} type="monotone" stroke={color[index]} fill={color[index]} fillOpacity={.12} strokeWidth={2}/>)}</ChartType></ResponsiveContainer></div> : <div className="empty chart-empty"><Activity size={23}/>No observations in this time range</div>}</Panel>;
}
function LoginScreen({ onLogin }: { onLogin: (user: Viewer) => void }) {
  return <main className="login"><div className="login-copy"><Brand/><h1>Healthcare integration<br/>operations console</h1><p>Monitor interfaces, trace transactions, and manage incidents from one workspace.</p></div><Panel title="Sign in"><Form fields={[{key:'name',label:'Username',value:'admin'},{key:'password',label:'Password',type:'password'}]} submit="Sign in" onSave={async values => onLogin(await api('login','POST',values))}/></Panel></main>;
}
function Brand() { return <div className="brand"><span><HeartPulse size={23}/></span><div><strong>ClinicalPulse</strong><small>Integration operations</small></div></div>; }
function Dashboard({ data }: { data: Row }) {
  const count = (state: string) => data.interfaces.find((row: Row) => row.state === state)?.count || 0;
  const cards = [
    ['Interfaces', data.interfaces.reduce((sum:number, row: Row) => sum + row.count, 0), Network, count('healthy') + ' healthy · ' + count('unavailable') + ' unavailable'],
    ['Transactions', data.total, Activity, data.success + ' successful · ' + data.failure + ' failed'],
    ['Error rate', data.error_rate == null ? '—' : display(data.error_rate) + '%', TriangleAlert, data.pending + ' pending · ' + data.retries + ' retries'],
    ['p95 latency', data.p95 == null ? '—' : display(data.p95) + ' ms', ChartNoAxesCombined, display(data.median) + ' ms median · ' + display(data.p99) + ' ms p99'],
    ['Active alerts', data.alerts, Bell, data.incidents + ' open incidents'],
    ['Throughput', display(data.throughput), GitBranch, 'Events per minute'],
  ] as const;
  return <><div className="cards">{cards.map(([title,value,Icon,note]) => <section key={title} className="stat"><div><span>{title}</span><Icon size={17}/></div><strong>{display(value)}</strong><small>{note}</small></section>)}</div><div className="charts"><Chart title="Transaction volume" data={data.series} keys={['volume']}/><Chart title="Success and failure" data={data.series} keys={['success','failure']}/><Chart title="Latency trend (ms)" data={data.series} keys={['mean_latency']}/><Chart title="Queue events" data={data.series} keys={['queue']}/><Chart title="Protocol distribution" data={data.protocols} keys={['total']} categorical/><Chart title="Error categories" data={data.errors} keys={['total']} categorical/><Chart title="Highest-failure interfaces" data={data.top_failures} keys={['total']} categorical/><Chart title="Sampled availability (%)" data={data.availability.filter((row: Row)=>row.samples).map((row: Row)=>({...row,category:row.id}))} keys={['availability']} categorical/><Panel title="Availability observations"><Table rows={data.availability} columns={['id','samples','availability']}/></Panel></div></>;
}
function Workspace({ user, endSession }: { user: Viewer; endSession: () => void }) {
  const initial = decodeURIComponent(location.hash.slice(1));
  const [page,setPage] = useState(nav.some(([name])=>name===initial) ? initial : 'Overview');
  const [theme,setTheme] = useState(localStorage.getItem('pulse-theme') || 'light');
  const [mobile,setMobile] = useState(false);
  const [connected,setConnected] = useState(false);
  const [revision,setRevision] = useState(0);
  const [period,setPeriod] = useState('60');
  const [start,setStart] = useState('');
  const [end,setEnd] = useState('');
  const [origin,setOrigin] = useState('');
  const [search,setSearch] = useState('');
  const [failure,setFailure] = useState('');
  const [group,setGroup] = useState('interface');
  const [notice,setNotice] = useState('');
  const [selected,setSelected] = useState<Row | null>(null);
  const [draft,setDraft] = useState<Row | null>(null);
  const [results,setResults] = useState<Row>({});
  const [loaded,setLoaded] = useState('');
  const [readError,setReadError] = useState('');
  const [token,setToken] = useState('');
  const engineer = user.role !== 'viewer';
  const admin = user.role === 'administrator';
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('pulse-theme', theme);
  }, [theme]);
  useEffect(() => {
    let stream: EventSource | undefined;
    const refresh = () => { setConnected(true); setRevision(value => value + 1); };
    const disconnect = () => {
      stream?.close();
      stream = undefined;
      setConnected(false);
    };
    const connect = () => {
      if (stream || !navigator.onLine) return;
      stream = new EventSource('/api/stream');
      stream.onopen = refresh;
      stream.addEventListener('update', refresh);
      stream.onerror = () => { setConnected(false); api('me').catch(error => { if (error.message === 'Sign in required') endSession(); }); };
    };
    connect();
    window.addEventListener('online', connect);
    window.addEventListener('offline', disconnect);
    return () => {
      stream?.close();
      window.removeEventListener('online', connect);
      window.removeEventListener('offline', disconnect);
    };
  }, [endSession]);
  function navigate(next: string, query = '') { setPage(next); location.hash = encodeURIComponent(next); setMobile(false); setSearch(query); setFailure(''); setSelected(null); setDraft(null); setNotice(''); setToken(''); }
  const windowQuery = useMemo(() => {
    const params = new URLSearchParams();
    if (period !== 'custom') params.set('minutes',period);
    else if (start && end) { params.set('start',String(new Date(start).getTime()/1000)); params.set('end',String(new Date(end).getTime()/1000)); }
    if (origin) params.set('origin',origin);
    return params.toString();
  },[period,start,end,origin]);
  const eventQuery = useMemo(() => {
    const params = new URLSearchParams();
    if (protocols[page]) params.set('protocol',protocols[page]);
    if (page === 'Failed transactions') params.set('status','failure');
    if (failure) params.set('failure',failure);
    if (origin) params.set('origin',origin);
    if (search) params.set(page === 'Correlation' ? 'correlation' : 'q',search);
    return params.toString();
  },[page,search,failure,origin]);
  useEffect(() => {
    let active = true;
    const paths: Record<string,string> = {};
    if (page === 'Overview' || page === 'Performance') paths.metrics = 'metrics?' + windowQuery;
    if (page === 'Performance') paths.report = 'report?group=' + group + '&' + windowQuery;
    if (eventPages.includes(page) && (page !== 'Correlation' || search)) paths.events = 'events?' + eventQuery;
    if (['Interfaces','Connected apps','Incidents','Alerts'].includes(page)) paths.interfaces = 'interfaces';
    if (page === 'Connected apps') paths.interfaces = 'connectors';
    if (page === 'Alerts') { paths.alerts = 'alerts'; paths.rules = 'rules'; }
    if (page === 'Incidents') paths.incidents = 'incidents';
    if (page === 'Data quality') paths.quality = 'quality';
    if (page === 'Simulation') paths.simulation = 'simulation';
    if (page === 'Audit log' && admin) paths.audit = 'audit';
    if (page === 'Administration' && admin) { paths.users = 'users'; paths.keys = 'keys'; }
    Promise.all(Object.entries(paths).map(async ([key,path]) => [key,await api(path)])).then(entries => {
      if (active) { setResults(Object.fromEntries(entries)); setLoaded(page); setReadError(''); }
    }).catch(error => { if (active) setReadError(error.message); });
    return () => { active = false; };
  },[page,windowQuery,eventQuery,group,revision,admin,search]);
  async function mutate(path: string, method: string, body?: unknown) {
    const result = await api(path,method,body); setRevision(value=>value+1); return result;
  }
  function action(run: () => Promise<unknown>) { setNotice(''); run().catch(error => setNotice(error.message)); }
  const interfaceOptions = (results.interfaces || []).map((row: Row) => row.id);
  const connectorFields: Field[] = [
    {key:'id',label:'Interface ID',value:draft?.id}, {key:'name',label:'Name',value:draft?.name},
    {key:'source',label:'Sending application',value:draft?.source}, {key:'destination',label:'Receiving application',value:draft?.destination},
    {key:'description',label:'Description',value:draft?.description,required:false}, {key:'owner',label:'Owner',value:draft?.owner || 'Integration Operations'},
    {key:'kind',label:'Probe type',options:['http','fhir','tcp','mllp','dicom'],value:draft?.kind},
    {key:'endpoint',label:'Authorized endpoint',value:draft?.endpoint}, {key:'ae_title',label:'Called AE title',value:draft?.ae_title || 'IMAGEFLOW_PACS'},
    {key:'interval',label:'Interval (seconds)',type:'number',value:draft?.interval || 30}, {key:'timeout',label:'Timeout (seconds)',type:'number',value:draft?.timeout || 3},
    {key:'enabled',label:'Enabled',type:'checkbox',value:draft?.enabled},
  ];
  const incidentFields: Field[] = [
    {key:'title',label:'Title',value:draft?.title}, {key:'interface',label:'Affected interface',options:interfaceOptions,value:draft?.interface},
    {key:'severity',label:'Severity',options:severity,value:draft?.severity || 'high'},{key:'engineer',label:'Assigned engineer',value:user.name},
  ];
  const select = (label: string, value: string, change: (s: string)=>void, options: [string,string][]) =>
    <label className="filter">{label}<select value={value} onChange={event=>change(event.target.value)}>{options.map(([key,text])=><option key={key} value={key}>{text}</option>)}</select></label>;
  const descriptions: Record<string,string> = { Overview:'Interface health, transaction throughput, and active incidents.', Performance:'Compare historical observations and export operational reports.', Simulation:'Generate bounded, reproducible test activity on the synthetic integration bus.', Correlation:'Inspect the chronological stages of a transaction across systems.', Interfaces:'Configure endpoints and review observed health states.', 'Connected apps':'Portfolio systems and their documented probe contracts.' };
  const hasRange = ['Overview','Performance'].includes(page);
  return <div className="shell"><aside className={mobile?'sidebar open':'sidebar'}><Brand/><nav aria-label="Workspace">{nav.filter(([item])=>admin || !['Audit log','Administration'].includes(item)).map(([name,Icon],index)=><React.Fragment key={name}>{[0,3,7,11,14].includes(index) && <span className="nav-group">{({0:'Workspace',3:'Transactions',7:'Operations',11:'Analytics',14:'Settings'} as Row)[index]}</span>}<button className={page===name?'active':''} onClick={()=>navigate(name)}><Icon size={17}/>{name}</button></React.Fragment>)}</nav><div className="account"><span>{user.name.slice(0,2).toUpperCase()}</span><div><strong>{user.name}</strong><small>{user.role}</small></div><button aria-label="Sign out" title="Sign out" onClick={()=>action(async()=>{await api('logout','POST');endSession();})}><LogOut size={16}/></button></div></aside>
    <div className="main"><header className="top"><button className="mobile-menu" aria-label="Toggle navigation" onClick={()=>setMobile(!mobile)}><Menu size={21}/></button><div className="breadcrumb">Operations <ChevronRight size={14}/> <strong>{page}</strong></div><div className="top-right"><span className={'connection ' + (connected?'online':'')}><i/>{connected?'Live updates':'Reconnecting'}</span><button aria-label="Toggle theme" title="Toggle theme" onClick={()=>setTheme(theme==='light'?'dark':'light')}>{theme==='light'?<Moon size={17}/>:<Sun size={17}/>}</button></div></header>
      <main className="content"><div className="page-heading"><div><h1>{page === 'Overview' ? 'Operations overview' : page}</h1>{descriptions[page] && <p>{descriptions[page]}</p>}</div><button className="icon-button" aria-label="Refresh" title="Refresh" onClick={()=>setRevision(value=>value+1)}><RefreshCw size={17}/></button></div>
      {(hasRange || eventPages.includes(page)) && <div className="toolbar">{hasRange && select('Time range',period,setPeriod,[['15','Last 15 minutes'],['60','Last hour'],['1440','Last 24 hours'],['10080','Last 7 days'],['custom','Custom range']])}{period==='custom' && hasRange && <><label className="filter">Start<input type="datetime-local" value={start} onChange={e=>setStart(e.target.value)}/></label><label className="filter">End<input type="datetime-local" value={end} onChange={e=>setEnd(e.target.value)}/></label></>}{select('Data source',origin,setOrigin,[['','All sources'],['connector','Connector'],['simulator','Synthetic']])}{eventPages.includes(page) && <label className="filter">{page==='Correlation'?'Correlation ID':'Search transactions'}<input value={search} maxLength={96} onChange={e=>setSearch(e.target.value)} placeholder={page==='Correlation'?'Enter exact correlation ID':'Event, correlation or operation'}/></label>}{page==='Failed transactions' && select('Failure category',failure,setFailure,[['','All categories'],...['transport','validation','authentication','authorization','rate_limit','server','ack_error','ack_rejection','association','transformation','processing'].map(value=>[value,value] as [string,string])])}</div>}
      {notice && <div className="notice" role="alert">{notice}</div>}{readError && <div className="notice" role="alert">{readError}</div>}
      {loaded!==page && !readError && <div className="empty" role="status">Loading {page.toLowerCase()}…</div>}
      {loaded===page && <>
        {page==='Overview' && results.metrics && <Dashboard data={results.metrics}/>}
        {['Interfaces','Connected apps'].includes(page) && <><Panel title={page==='Interfaces'?'Interface registry':'Application connectors'}><Table rows={(results.interfaces||[]).filter((row: Row)=>page==='Interfaces'||row.origin==='connector')} columns={page==='Interfaces'?['name','state','kind','origin','owner','checked','last_probe_ms','last_ok','last_failure','reason']:['name','description','endpoint','kind','state','reason']} actions={admin ? row=>row.origin==='connector' && <button onClick={()=>setDraft(row)}>Configure</button> : undefined}/></Panel>{page==='Connected apps' && (results.interfaces||[]).filter((row: Row)=>row.observation).map((row: Row)=><Panel key={row.id} title={row.name + ' · Latest connector snapshot'}><div className='panel-info'>{stamp(row.snapshot_at)}</div><Table rows={Object.entries(row.observation).map(([key,value])=>({metric:format(key),value}))} columns={['metric','value']}/></Panel>)}{admin && <Panel title={draft?'Edit interface':'Add interface'}><Form key={draft?.id || 'new'} fields={connectorFields} submit="Save interface" onSave={values=>mutate('interfaces','PUT',values)}/>{draft && <button className="panel-button" onClick={()=>setDraft(null)}>Add another interface</button>}</Panel>}</>}
        {eventPages.includes(page) && <><Panel title={page==='Correlation'?'Chronological trace':'Transaction records'}><Table rows={(results.events||[]).map((row: Row)=>({...row,...row.details}))} columns={['id','ts','interface','protocol','operation','stage','status','failure','origin',...(protocolColumns[page]||[]),...(page==='Failed transactions'?['review','retry_state','retry_outcome']:[])]} actions={row=><><button onClick={()=>setSelected(row)}>Inspect</button>{page!=='Correlation' && <button onClick={()=>navigate('Correlation',row.correlation)}>Trace</button>}{page==='Failed transactions' && engineer && <><button onClick={()=>action(()=>mutate('events/'+row.id+'/review','POST'))}>Mark reviewed</button>{row.origin==='simulator' && row.review && ['transport','server','rate_limit'].includes(row.failure) && row.attempt<3 && !row.retry_state && <button onClick={()=>action(()=>mutate('events/'+row.id+'/retry','POST'))}>Retry synthetic</button>}</>}</>}/></Panel>{selected && <Panel title="Event details"><div className="detail-grid">{Object.entries({...selected,...selected.details}).filter(([key])=>key!=='details').map(([key,value])=><div key={key}><small>{format(key)}</small><span>{timestamps.has(key)?stamp(typeof value === 'number' ? value : null):key==='origin'?originLabel(String(value)):display(value)}</span></div>)}</div>{selected.protocol==='HL7' && selected.origin==='simulator' && <button className="panel-button" onClick={()=>action(async()=>setSelected({...selected,preview:(await api('events/'+selected.id+'/hl7')).message}))}>Show redacted synthetic HL7</button>}<button className="panel-button" onClick={()=>setSelected(null)}>Close details</button></Panel>}</>}
        {page==='Alerts' && <><Panel title="Alert history"><Table rows={results.alerts||[]} columns={['id','interface','origin','condition','severity','observed','started','ack_at','ack_by','resolved','cause']} actions={engineer?row=><>{!row.ack_at && !row.resolved && <button onClick={()=>action(()=>mutate('alerts/'+row.id+'/ack','POST'))}>Acknowledge</button>}{!row.resolved && <button onClick={()=>action(()=>mutate('alerts/'+row.id+'/resolve','POST'))}>Resolve alert</button>}<button onClick={()=>{navigate('Incidents');setDraft({alert:row.id,title:format(row.condition)+' on '+row.interface,interface:row.interface,severity:row.severity});}}>Create incident</button></>:undefined}/></Panel><Panel title="Alert rules"><Table rows={results.rules||[]} columns={['id','interface','condition','severity','threshold','window','minimum','consecutive','cooldown','enabled']} actions={engineer?row=><button onClick={()=>setDraft(row)}>Edit rule</button>:undefined}/>{engineer && <Form key={draft?.id || 'rule'} fields={[{key:'id',label:'Rule ID',value:draft?.id},{key:'interface',label:'Interface',options:interfaceOptions,value:draft?.interface},{key:'condition',label:'Condition',options:conditions,value:draft?.condition},{key:'severity',label:'Severity',options:severity,value:draft?.severity || 'warning'},...([['threshold',1],['window',300],['minimum',1],['consecutive',1],['cooldown',60]] as const).map(([key,value])=>({key,label:format(key),type:'number',value:draft?.[key]??value})),{key:'enabled',label:'Enabled',type:'checkbox',value:draft?.enabled??1}]} submit="Save rule" onSave={values=>mutate('rules','PUT',values)}/>}</Panel></>}
        {page==='Incidents' && <><Panel title="Incident register"><Table rows={results.incidents||[]} columns={['id','title','interface','severity','engineer','state','opened','resolved','detection_seconds','resolution_seconds']} actions={row=><button onClick={()=>action(async()=>setSelected({...row,timeline:await api('incidents/'+row.id+'/timeline')}))}>Open incident</button>}/></Panel>{selected && <Panel title={selected.title}><Table rows={selected.timeline} columns={['ts','actor','state','note']}/>{selected.state==='resolved' && <div className='detail-grid'><div><small>Resolution summary</small><span>{selected.summary}</span></div><div><small>Root cause</small><span>{selected.root}</span></div></div>}{engineer && selected.state!=='resolved' && <Form key={selected.id} fields={[{key:'state',label:'State',options:['open','investigating','monitoring','resolved'],value:selected.state},{key:'note',label:'Timeline note'},{key:'summary',label:'Resolution summary',required:false},{key:'root',label:'Root cause category',required:false}]} submit="Update incident" onSave={async values=>{await mutate('incidents/'+selected.id,'PATCH',values);setSelected({...selected,...values,timeline:await api('incidents/'+selected.id+'/timeline')});}}/>}</Panel>}{engineer && <Panel title="Create incident"><Form key={draft?.alert || 'manual'} fields={incidentFields} submit="Create incident" onSave={values=>mutate('incidents','POST',{...values,alert:draft?.alert??null})}/></Panel>}</>}
        {page==='Performance' && results.metrics && <><div className="toolbar">{select('Group report by',group,setGroup,['interface','source','destination','protocol','operation','failure'].map(value=>[value,format(value)]))}<a className="button" href={'/api/report?format=csv&group='+group+'&'+windowQuery}>Export CSV</a><a className="button" href={'/api/report?group='+group+'&'+windowQuery}>Open JSON</a></div><Panel title="Performance report"><Table rows={results.report||[]} columns={['category','total','success','failure','pending','mean_latency']}/></Panel><Panel title="Incident response times"><Table rows={[results.metrics.incident_durations]} columns={['detection_samples','mttd','resolution_samples','mttr']}/></Panel><Dashboard data={results.metrics}/></>}
        {page==='Data quality' && <Panel title="Validation and duplicate counters"><Table rows={results.quality||[]} columns={['kind','count']}/></Panel>}
        {page==='Simulation' && results.simulation && <Panel title="Synthetic traffic generator"><div className="panel-info"><Badge value="simulator"/><span role="status">{results.simulation.enabled?'Running':'Stopped'} · {results.simulation.scenario}</span></div>{engineer && <><Form fields={[{key:'scenario',label:'Scenario',options:scenarios,value:results.simulation.scenario},{key:'rate',label:'Events per second (1–25)',type:'number',value:results.simulation.rate},{key:'seed',label:'Random seed',type:'number',value:results.simulation.seed}]} submit="Start scenario" onSave={values=>mutate('simulation','PUT',{...values,enabled:true})}/><button className="panel-button" disabled={!results.simulation.enabled} onClick={()=>action(()=>mutate('simulation','PUT',{...results.simulation,enabled:false}))}>Stop simulation</button></>}</Panel>}
        {page==='Audit log' && admin && <Panel title="Administrative activity"><Table rows={results.audit||[]} columns={['ts','actor','action','target']}/></Panel>}
        {page==='Administration' && admin && <><Panel title="User accounts"><Table rows={results.users||[]} columns={['name','role']}/><Form fields={[{key:'name',label:'Username'},{key:'password',label:'New password (14+ characters)',type:'password'},{key:'role',label:'Role',options:['viewer','engineer','administrator']}]} submit="Save account and revoke sessions" onSave={values=>mutate('users','PUT',values)}/></Panel><Panel title="Machine ingestion credentials"><Table rows={results.keys||[]} columns={['name','source']} actions={row=><button onClick={()=>action(()=>mutate('keys/'+encodeURIComponent(row.name),'DELETE'))}>Revoke</button>}/><Form fields={[{key:'name',label:'Credential name'},{key:'source',label:'Allowed source identifier'}]} submit="Issue or rotate credential" onSave={async values=>setToken((await mutate('keys','PUT',values)).token)}/>{token && <div className="notice" role="status">Copy this credential now <code>{token}</code><button onClick={()=>setToken('')}>Dismiss</button></div>}</Panel></>}
      </>}
      <footer><span><CircleHelp size={14}/> Synthetic-data workspace</span><a href="/docs">API reference</a></footer></main>
    </div></div>;
}
function App() {
  const [user,setUser] = useState<Viewer|null>(null);
  const [ready,setReady] = useState(false);
  const endSession = React.useCallback(()=>setUser(null),[]);
  useEffect(()=>{api<Viewer>('me').then(setUser).catch(()=>{}).finally(()=>setReady(true));window.addEventListener('pulse-expired',endSession);return()=>window.removeEventListener('pulse-expired',endSession);},[endSession]);
  return ready ? user ? <Workspace user={user} endSession={endSession}/> : <LoginScreen onLogin={setUser}/> : <div className="empty">Opening ClinicalPulse…</div>;
}
createRoot(document.getElementById('root')!).render(<App/>);
