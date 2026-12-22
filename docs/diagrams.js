const root = 'https://github.com/shriyashsawant/Day32-40-KnowledgeHub/blob/main/';
const assessmentGraph = 'claims/assessment_graph.py', specialists = 'claims/assessment_agents.py';
const report = 'claims/assessment_nodes.py', chatGraph = 'chat/chat_graph.py';
const views = {
  system: {
    tab: 'System', title: 'How requests reach the backend',
    description: 'Streamlit signs in through FastAPI. The API issues a JWT and checks the user’s role and access on later requests.',
    // Each box has a center, width, title, detail, source path and optional style.
    nodes: {
      ui: [580,40,384,'Streamlit workspace','Customer · Officer · Reviewer','frontend/app.py','mint'],
      api: [580,149,384,'FastAPI','Check token and permissions','api/api.py','dark'],
      intake: [174,264,336,'Intake and records','Submissions · Claims · Timelines','api/intake.py'],
      assess: [580,264,336,'Assessment graph','Checks · Report · Human review',assessmentGraph,'mint'],
      chat: [986,264,336,'Chat service and graph','Gemini · Five Python tools','chat/chat_agent.py','mint'],
      records: [174,395,336,'SQLite · Business data','Submissions, claims and policies','data/claim_intake.py'],
      reviews: [580,395,336,'SQLite · Review data','Checkpoints, reports and decisions','claims/checkpoints.py'],
      history: [986,395,336,'SQLite · Chat history','Sessions, messages and sources','data/chat_history.py']
    },
    // Edges use source, destination, SVG route and an optional label and position.
    edges: [
      ['ui','api','M580 76V110','GET / POST',653,94],
      ['api','intake','M462 185V201H174V225'],
      ['api','assess','M580 185V225'],
      ['api','chat','M698 185V201H986V225'],
      ['intake','records','M174 300V356','Read and write',174,330],
      ['assess','reviews','M580 300V356','Save and resume',580,330],
      ['chat','history','M986 300V356','Load and save',986,330]
    ],
    note:'One SQLite file serves all three paths. Both graphs can read claims. Assessment uses local PDFs. Chat can query Chroma.'
  },
  journey: {
    tab: 'Claim journey', title: 'How a request becomes a reviewed claim',
    description: 'Registration saves the claim first. If assessment fails, the officer can retry from Claim records using the same claim ID.',
    nodes: {
      submit:[140,90,264,'Customer submits','Policy, damage and evidence','frontend/ui/intake.py','mint'],
      check:[531,90,302,'Officer checks evidence','Are required items present?','data/intake_rules.py'],
      register:[990,90,316,'Officer registers','Save the claim and officer note','data/claim_intake.py'],
      assess:[990,239,316,'Start assessment','Prepare a report for review','api/cases.py','mint'],
      review:[531,239,302,'Reviewer decides','Save the decision and reason','data/reviews.py','dark'],
      outcome:[140,239,264,'Record outcome','Approval or override','data/reviews.py'],
      reply:[531,393,302,'Customer replies','Add a note to the timeline','data/claim_timeline.py','warm'],
      confirm:[990,393,316,'Officer confirms','Start a new assessment','frontend/ui/claims.py','warm']
    },
    edges:[
      ['submit','check','M272 90H377'],
      ['check','submit','M531 54V19H140V51','Missing items · Update the same request',335,19,true],
      ['check','register','M682 90H829','Complete',755,90],
      ['register','assess','M990 126V200','New API call',990,163],
      ['assess','review','M832 239H685','Report',755,239],
      ['review','outcome','M380 239H275'],
      ['review','reply','M531 275V354','Request more information',531,316,true],
      ['reply','confirm','M682 393H829'],
      ['confirm','assess','M990 357V278','Reassess',990,316,true]
    ],
    note:'A customer reply adds context for the reviewer. It does not verify evidence or change the estimate automatically.'
  },
  assessment: {
    tab:'Assessment', title:'Three checks feed one preliminary report',
    description:'LangGraph runs three Python specialists in parallel. Validation retries only temporary failures, up to twice per check.',
    nodes:{
      __start__:[101,44,170,'START','Claim ID',assessmentGraph,'dark'],
      load_claim:[101,188,192,'Load claim','Read SQLite',report],
      policy_agent:[400,44,260,'Policy agent','Dates and exclusions',specialists,'mint'],
      evidence_agent:[400,188,260,'Evidence agent','Local policy and SOP PDFs',specialists,'mint'],
      estimate_agent:[400,332,260,'Estimate agent','Parts, labour and tax',specialists,'mint'],
      validate_results:[716,188,208,'Validate results','Keep valid results','claims/assessment_supervisor.py'],
      prepare_report:[1013,188,278,'Prepare report','Optional Gemini wording check',report,'warm'],
      await_human_review:[1013,416,278,'Pause for review','SQLite checkpoint',report,'warm'],
      apply_human_decision:[616,416,252,'Save decision','Append to audit history',report],
      __end__:[101,416,170,'END','Stop this run',assessmentGraph,'dark']
    },
    edges:[
      ['__start__','load_claim','M101 80V149'],
      ['load_claim','__end__','M101 224V377','Claim missing',101,296,true],
      ['load_claim','policy_agent','M197 188H233V44H267'],
      ['load_claim','evidence_agent','M197 188H267'],
      ['load_claim','estimate_agent','M197 188H233V332H267'],
      ['policy_agent','validate_results','M530 60H679V149'],
      ['evidence_agent','validate_results','M530 171H609'],
      ['estimate_agent','validate_results','M530 316H679V227'],
      ['validate_results','policy_agent','M753 152V24H533','Retry',639,24,true],
      ['validate_results','evidence_agent','M612 207H533','Retry',571,234,true],
      ['validate_results','estimate_agent','M753 224V352H533','Retry',639,352,true],
      ['validate_results','prepare_report','M820 188H871'],
      ['prepare_report','await_human_review','M1013 224V377','Save report and request',1013,296],
      ['await_human_review','apply_human_decision','M874 416H745','Resume',809,416],
      ['apply_human_decision','__end__','M490 416H189']
    ],
    note:'The report flags unresolved issues. FastAPI resumes the paused run with the reviewer’s decision.'
  },
  chat:{
    tab:'Chat', title:'How Gemini uses tools to answer a question',
    description:'An officer asks, “What would it cost to repair CLM-1001?” FastAPI loads the session and passes the question to Gemini.',
    nodes:{
      __start__:[140,86,262,'START','Question and history',chatGraph,'dark'],
      agent:[580,86,360,'Gemini agent','Answer directly or call tools',chatGraph,'mint'],
      tools:[580,296,360,'Python tools','Run only the requested calls','chat/chat_tools.py'],
      __end__:[1020,86,262,'END','Final reply',chatGraph,'dark']
    },
    edges:[
      ['__start__','agent','M271 86H397'],
      ['agent','__end__','M760 86H886','Answer',824,86],
      ['agent','tools','M484 122V257','Tool calls',484,193],
      ['tools','agent','M676 260V125','Results',676,193,true]
    ],
    captions:[
      [142,268,'Four record tools','Claims · Policies','Coverage · Repair costs'],
      [1018,268,'Document tool','Policies and procedures','History for reviewers only'],
      [580,396,'Example · INR 10,089','The Python estimate tool applies the rate card. Gemini explains the calculation.']
    ],
    note:'The API collects sources and saves the reply in SQLite. Each new turn loads the conversation again.'
  },
  search:{
    tab:'Document search',title:'How chat finds supporting pages',
    description:'Indexing runs separately. At question time, both searches use the same role and document filters.',
    nodes:{
      pages:[137,49,260,'Load PDFs','Keep page metadata','ingest/loaders.py'],
      chunk:[431,49,246,'Split passages','Recursive text splitter','ingest/chunking.py'],
      embed:[725,49,254,'Embed text','Gemini embeddings','ingest/embeddings.py'],
      store:[1021,49,262,'Chroma','Store text and vectors','ingest/vector_store.py','dark'],
      filter:[137,278,260,'Filter by role','Limit permitted sources','retrieve/metadata.py','mint'],
      dense:[461,200,262,'Similarity search','Match meaning','retrieve/claims_rag.py'],
      bm25:[461,356,262,'BM25 search','Match words','retrieve/hybrid_search.py'],
      fuse:[764,278,230,'Combine rankings','Reciprocal rank fusion','retrieve/hybrid_search.py','mint'],
      cite:[1043,278,218,'Cite pages','Return to the tool','retrieve/claims_rag.py']
    },
    edges:[
      ['pages','chunk','M267 49H305'],
      ['chunk','embed','M554 49H595'],
      ['embed','store','M852 49H887'],
      ['store','filter','M1021 85V125H137V239','Indexed collection',580,125],
      ['filter','dense','M267 278H298V200H327'],
      ['filter','bm25','M267 278H298V356H327'],
      ['dense','fuse','M592 200H621V261H646'],
      ['bm25','fuse','M592 356H621V295H646'],
      ['fuse','cite','M879 278H931']
    ],
    captions:[[775,402,'Example · SOP-002, page 1','An officer can verify the photo guidance on the cited page.']],
    note:'Assessment uses a separate keyword search over local policy and procedure PDFs. It can run without the chat index.'
  }
};

const escapeText = text => text.replaceAll('&','&amp;').replaceAll('<','&lt;');
function sourceUrl(path, local) {
  const file = /^(frontend|backend)\//.test(path) ? path : 'backend/src/knowledge_hub/'+path;
  return (local ? '../' : root) + file;
}

function diagram(key, local = false) {
  const view = views[key];
  const color = {normal:'#006e66', retry:'#9f471a'};
  const markers = Object.entries(color).map(([type,ink]) =>
    `<marker id="${key}-${type}" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0L7 3.5L0 7Z" fill="${ink}"/></marker>`);
  const paths = view.edges.map(([from,to,d,label,x,y,back]) => {
    const type = back ? 'retry' : 'normal';
    const width = label ? label.length*8.25+10 : 0;
    return `<g data-route="${from} ${to}">
      <path d="${d}" fill="none" stroke="${color[type]}" stroke-width="2.2" stroke-linejoin="round" ${back?'stroke-dasharray="6 5"':''} marker-end="url(#${key}-${type})"/>
      ${label ? `<rect x="${x-width/2}" y="${y-13}" width="${width}" height="26" rx="6" fill="#fff"/>
      <text x="${x}" y="${y+5}" font-size="16" font-weight="bold" fill="${color[type]}">${label}</text>` : ''}
    </g>`;
  });
  const nodes = Object.entries(view.nodes).map(([id,[x,y,w,title,detail,path,tone]]) => {
    const [bg,stroke,fg,sub] = {
      mint:['#dcf3eb','#76b8a7','#102f3d','#215f58'],
      warm:['#fce8d9','#d7a082','#102f3d','#883d15'],
      dark:['#102f3d','#102f3d','#fff','#9ce6cd']
    }[tone] || ['#fff','#94b6b1','#102f3d','#435f69'];
    const target = sourceUrl(path, local);
    return `<a href="${target}" target="_blank" rel="noopener" data-node="${id}" aria-label="${title}, open ${path}">
      <title>${id} · ${path}</title>
      <rect x="${x-w/2}" y="${y-36}" width="${w}" height="72" rx="11" fill="${bg}" stroke="${stroke}" stroke-width="1.6"/>
      <text x="${x}" y="${y-3}" fill="${fg}" font-size="21" font-weight="bold">${title}</text>
      <text x="${x}" y="${y+21}" fill="${sub}" font-size="17">${detail}</text>
    </a>`;
  });
  const captions = (view.captions || []).map(([x,y,title,...lines]) =>
    `<text x="${x}" y="${y}" fill="#006e66" font-size="19" font-weight="bold">${title}</text>`+
    lines.map((line,i)=>`<text x="${x}" y="${y+28+i*24}" font-size="18" fill="#435f69">${line}</text>`).join(''));
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 500" aria-label="${view.title}" font-family="Arial, sans-serif" text-anchor="middle">
    <defs>${markers.join('')}</defs>
    ${paths.join('\n')}
    ${nodes.join('\n')}
    ${captions.join('\n')}
    <text x="580" y="483" fill="#435f69" font-size="18">${escapeText(view.note)}</text>
  </svg>`;
}
