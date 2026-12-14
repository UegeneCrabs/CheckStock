(function(scope) {
    'use strict';
    const sum = values => { const numbers = values.filter(v => typeof v === 'number' && Number.isFinite(v)); return numbers.length ? numbers.reduce((a,b) => a+b,0) : null; };
    const ratio = (a,b) => a != null && b > 0 ? a/b*100 : null;
    const metricKey = row => JSON.stringify([row.store_slug, row.metricIdentity === 'fullArticle' ? String(row.article) : String(row.article).split(' / ')[0].trim()]);
    function unique(rows) {
        const result = new Map();
        rows.forEach(row => { const key = metricKey(row); if (!result.has(key)) result.set(key, []); result.get(key).push(row); });
        return [...result.values()];
    }
    function shared(rows, value) {
        const values = new Set(rows.map(value).filter(v => v != null));
        return values.size === 1 ? [...values][0] : null;
    }
    function trendChange(values) {
        const first=values?.[0], last=values?.at(-1);
        return first!=null&&last!=null?last-first:null;
    }
    function summaryValue(rows, period, key, marketplace) {
        const value = row => period ? row[period]?.[key] : row[key];
        if (['goal','newGoal','turnover','fbs','fbo','ff','inboundFbo'].includes(key)) return sum(rows.map(value));
        if (key === 'stock') {
            if (marketplace === 'WB') return sum(rows.map(value));
            return sum(['fbs','fbo','ff','fromCustomer'].map(component => summaryValue(rows,null,component)));
        }
        if (key === 'salesTrend') {
            const cards=unique(rows);
            return [0,1,2].map(index=>sum(cards.map(group=>shared(group,row=>value(row)?.[index]))));
        }
        if (['fact','impressions','fromCustomer'].includes(key)) return sum(unique(rows).map(group => shared(group,value)));
        return null;
    }
    function summaryDetails(rows, period, key, marketplace) {
        const A = scope.CheckStockAnalyzer;
        const field = period ? period + '.' + key : key;
        const weights = {
            ctr:['clicks','impressions'], drr:['spend','boughtAmount'], roi:['profit','purchase'],
            cartConversion:['cartAdds','cartOpens'], orderConversion:['orderCount','orderCarts'],
        }[key];
        if (period && weights) {
            return A.weightedSummary(rows, field, row => row[period]?.weights?.[weights[0]], row => row[period]?.weights?.[weights[1]]);
        }
        const value = summaryValue(rows, period, key, marketplace);
        const quality = A.mergeQuality(rows.map(row => A.metricQuality(row, field)));
        if (key !== 'newGoal' && value != null && rows.some(row => (period ? row[period]?.[key] : row[key]) == null)) quality.partial = true;
        return {...quality, value};
    }
    const summary = (rows, period, key, marketplace) => summaryDetails(rows, period, key, marketplace).value;
    function monday(iso) { const d=new Date(iso+'T12:00:00Z'); d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7); return d.toISOString().slice(0,10); }
    function shift(iso, days) { const d=new Date(iso+'T12:00:00Z'); d.setUTCDate(d.getUTCDate()+days); return d.toISOString().slice(0,10); }
    const moscowDateFormat = new Intl.DateTimeFormat('en-CA', {timeZone:'Europe/Moscow',year:'numeric',month:'2-digit',day:'2-digit'});
    function moscowToday(now=new Date()) {
        const parts=Object.fromEntries(moscowDateFormat.formatToParts(now).map(part=>[part.type,part.value]));
        return `${parts.year}-${parts.month}-${parts.day}`;
    }
    function canEditComment(canEdit, kind, week, today=moscowToday()) {
        return !!canEdit && (kind!=='decision' || week===monday(today));
    }
    function weeklyCommentColumns(weeks, kind='decision', width=165) {
        return weeks.map(w=>({id:'week-'+w.start,key:'week-'+w.start,label:`W${w.number} · ${w.year}`,group:'history',width,type:'comment',week:w.start,kind,readOnly:kind==='decision'}));
    }
    function commentPresentation(item, canEdit, readOnly=false, today=moscowToday()) {
        const editable=!readOnly && canEditComment(canEdit,item.kind,item.week,today);
        const empty=!editable && !item.text && !item.meta && !item.dirty && !item.pending && !item.error;
        return {editable,empty};
    }
    // One state per logical field, shared by table and drawer. A response to an
    // older request must never erase text typed while that request was running.
    class Drafts {
        constructor(send, notify=()=>{}, {
            read=(row,week,kind)=>row.comments?.[week+':'+kind],
            write=(item,record)=>{item.row.comments[item.week+':'+item.kind]=record;},
        }={}) {
            this.send=send; this.notify=notify; this.read=read; this.write=write; this.items=new Map();
        }
        key(row, week, kind) { return JSON.stringify([row.store_slug,row.article,week,kind]); }
        get(row, week, kind) {
            const key=this.key(row,week,kind);
            if (!this.items.has(key)) {
                const saved=this.read(row,week,kind);
                this.items.set(key,{key,row,week,kind,text:saved?.text || '',saved:saved?.text || '',version:saved?.version || 0,meta:saved,dirty:false,error:null,pending:null,timer:null});
            }
            return this.items.get(key);
        }
        edit(item,text) { item.text=text; item.dirty=text!==item.saved || !!item.error; clearTimeout(item.timer); item.timer=setTimeout(()=>this.save(item),5000); this.notify(item); }
        async save(item) {
            clearTimeout(item.timer);
            if (item.pending) { await item.pending; if (item.error) return false; return this.save(item); }
            if (!item.dirty) return !item.error;
            if (item.error?.conflict) return false;
            const text=item.text;
            item.error=null;
            item.pending=(async()=>{
                try {
                    const saved=await this.send({store:item.row.store_slug,article:item.row.article,week:item.week,kind:item.kind,text,version:item.version});
                    item.saved=saved.text; item.version=saved.version; item.meta=saved;
                    if(item.text===text) item.text=item.saved;
                    item.dirty=item.text!==item.saved;
                    this.write(item,saved);
                } catch(error) { item.error=error; item.dirty=true; }
            })();
            this.notify(item);
            await item.pending; item.pending=null; this.notify(item);
            if (!item.error && item.dirty) return this.save(item);
            return !item.error;
        }
        async flush() { return (await Promise.all([...this.items.values()].map(item=>this.save(item)))).every(Boolean); }
        dirty() { return [...this.items.values()].some(item=>item.dirty || item.pending || item.error); }
        resolve(item, latest, keepDraft) {
            item.version=latest?.version || 0; item.saved=latest?.text || ''; item.meta=latest;
            if (!keepDraft) item.text=item.saved;
            this.write(item,latest);
            item.dirty=item.text!==item.saved; item.error=null; this.notify(item);
        }
    }
    scope.EphemeridesModel={sum,ratio,unique,shared,trendChange,summary,summaryDetails,monday,shift,moscowToday,canEditComment,weeklyCommentColumns,commentPresentation,Drafts};
})(typeof window==='undefined'?globalThis:window);
