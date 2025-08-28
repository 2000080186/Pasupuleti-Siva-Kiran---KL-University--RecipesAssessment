import React, { useState, useEffect } from "react";

function RecipeCard({ r }) {
  return (
    <div style={{border: "1px solid #ddd", padding: 12, borderRadius: 6, marginBottom: 10}}>
      <h3 style={{margin: 0}}>{r.title} {r._score ? <small>({r._score.toFixed(3)})</small> : null}</h3>
      <p style={{margin: "6px 0"}}><strong>Cuisine:</strong> {r.cuisine || "—"} | <strong>Rating:</strong> {r.rating || "—"}</p>
      <p style={{margin: "6px 0"}}>{r.description ? r.description.slice(0, 180) + "…" : ""}</p>
      <p style={{margin: "6px 0"}}><strong>Ingredients:</strong> {(r.ingredients || []).slice(0,4).join(", ")}{(r.ingredients||[]).length>4 ? ", …": ""}</p>
    </div>
  );
}

export default function App() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [perPage] = useState(10);
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [sortBy, setSortBy] = useState("rating");
  const [order, setOrder] = useState("desc");
  const [mlMode, setMlMode] = useState(true);

  async function fetchData() {
    if (mlMode) {
      if (!q) { setItems([]); setTotal(0); return; }
      const url = `/search_ml?q=${encodeURIComponent(q)}&top_n=${perPage}`;
      const res = await fetch(url);
      const data = await res.json();
      setItems(data.items || []);
      setTotal(data.total || 0);
    } else {
      const params = new URLSearchParams({ page, per_page: perPage, sort_by: sortBy, order });
      if (q) params.append("q", q);
      const url = `/recipes?${params.toString()}`;
      const res = await fetch(url);
      const data = await res.json();
      setItems(data.items || []);
      setTotal(data.total || 0);
    }
  }

  useEffect(() => {
    fetchData();
    // eslint-disable-next-line
  }, [page, sortBy, order, mlMode]);

  return (
    <div style={{maxWidth: 900, margin: "18px auto", fontFamily: "Segoe UI, Roboto, sans-serif"}}>
      <h1 style={{marginBottom: 6}}>Recipe Explorer</h1>

      <div style={{display: "flex", gap: 8, marginBottom: 12}}>
        <input
          placeholder={mlMode ? "ML search: type a query and press Enter" : "Text search across recipes"}
          value={q}
          onChange={(e)=>setQ(e.target.value)}
          onKeyDown={(e)=>{ if(e.key === "Enter"){ setPage(1); fetchData(); } }}
          style={{flex:1, padding:8, borderRadius:6, border:"1px solid #ccc"}}
        />
        <button onClick={() => { setPage(1); fetchData(); }} style={{padding:"8px 12px"}}>Search</button>
        <label style={{display:"flex", alignItems:"center", gap:6}}>
          <input type="checkbox" checked={mlMode} onChange={(e)=>setMlMode(e.target.checked)} />
          ML
        </label>
      </div>

      <div style={{display:"flex", justifyContent:"space-between", marginBottom: 12}}>
        <div>
          <label>Sort:
            <select value={sortBy} onChange={(e)=>setSortBy(e.target.value)} style={{marginLeft:8}}>
              <option value="rating">rating</option>
              <option value="title">title</option>
              <option value="total_time">total_time</option>
            </select>
            <select value={order} onChange={(e)=>setOrder(e.target.value)} style={{marginLeft:8}}>
              <option value="desc">desc</option>
              <option value="asc">asc</option>
            </select>
          </label>
        </div>
        <div><strong>Total:</strong> {total}</div>
      </div>

      <div>
        {items.map(it => <RecipeCard key={it.id} r={it} />)}
      </div>

      <div style={{display:"flex", gap:8, justifyContent:"center", marginTop: 12}}>
        <button disabled={page<=1} onClick={()=>{setPage(page-1); fetchData();}}>Prev</button>
        <div style={{padding:"6px 12px", background:"#f3f3f3", borderRadius:6}}>Page {page}</div>
        <button disabled={items.length < perPage} onClick={()=>{setPage(page+1); fetchData();}}>Next</button>
      </div>
    </div>
  );
}
