
import streamlit as st
import pandas as pd
import plotly.express as px
from pathlib import Path

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
st.title("Zippto Night Owl: are late-night orders making or losing money?")
st.caption("Cleaned delivered orders since 28 Sep 2026 · IST · Contribution margin follows the supplied cost-sheet formula.")
DATA = Path(__file__).parent / "dashboard_orders.zip"

@st.cache_data
def load_data():
    df = pd.read_csv(DATA, compression="zip", parse_dates=["created_ist"]) 
    df["week"] = df["week"].astype(str)
    df["hour_band"] = df["hour_band"].astype(str)
    df["city"] = df["city"].astype(str)
    df["experiment_group"] = df["experiment_group"].fillna("unassigned")
    return df

df = load_data()
st.sidebar.header("Filters")
cities = st.sidebar.multiselect("City", sorted(df["city"].dropna().unique()), default=sorted(df["city"].dropna().unique()))
bands = st.sidebar.multiselect("Hour band", sorted(df["hour_band"].dropna().unique()), default=sorted(df["hour_band"].dropna().unique()))
weeks = st.sidebar.multiselect("Week", sorted(df["week"].dropna().unique()), default=sorted(df["week"].dropna().unique()))
groups = st.sidebar.multiselect("Experiment group", sorted(df["experiment_group"].dropna().unique()), default=sorted(df["experiment_group"].dropna().unique()))

f = df[
    df["city"].isin(cities) &
    df["hour_band"].isin(bands) &
    df["week"].isin(weeks) &
    df["experiment_group"].isin(groups)
].copy()

if f.empty:
    st.warning("No orders match the selected filters.")
    st.stop()

orders = len(f)
gmv = f["gmv"].sum()
aov = f["gmv"].mean()
cm = f["contribution_margin"].mean()
ontime = (f["delivered_minutes"] <= f["promised_minutes"]).mean() * 100
night = f[f["is_night"].astype(bool)]
night_cust = night.groupby("customer_id").size()
repeat = (night_cust.ge(2).mean()*100) if len(night_cust) else 0

c1,c2,c3,c4,c5,c6 = st.columns(6)
c1.metric("Delivered orders", f"{orders:,}")
c2.metric("GMV", f"₹{gmv:,.0f}")
c3.metric("AOV", f"₹{aov:,.2f}")
c4.metric("Contribution / order", f"₹{cm:,.2f}")
c5.metric("On-time", f"{ontime:.1f}%")
c6.metric("Night repeat rate", f"{repeat:.1f}%")

st.divider()
left,right = st.columns(2)
with left:
    by_city = f.groupby("city",as_index=False).agg(orders=("order_id","count"),cm_per_order=("contribution_margin","mean"))
    fig = px.bar(by_city,x="city",y="cm_per_order",color="city",title="Contribution margin per order by city")
    fig.add_hline(y=0,line_dash="dash")
    st.plotly_chart(fig,use_container_width=True)
with right:
    by_week = f.groupby("week",as_index=False).agg(orders=("order_id","count"),gmv=("gmv","sum"),cm=("contribution_margin","mean"))
    fig = px.line(by_week,x="week",y="orders",markers=True,title="Delivered orders by week")
    st.plotly_chart(fig,use_container_width=True)

left,right = st.columns(2)
with left:
    by_band = f.groupby("hour_band",as_index=False).agg(orders=("order_id","count"),cm_per_order=("contribution_margin","mean"))
    fig = px.bar(by_band,x="hour_band",y="cm_per_order",title="Contribution margin by hour band")
    fig.add_hline(y=0,line_dash="dash")
    st.plotly_chart(fig,use_container_width=True)
with right:
    exp = f.groupby("experiment_group",as_index=False).agg(orders=("order_id","count"),aov=("gmv","mean"),cm=("contribution_margin","mean"))
    fig = px.bar(exp,x="experiment_group",y="cm",title="Contribution margin by experiment group")
    fig.add_hline(y=0,line_dash="dash")
    st.plotly_chart(fig,use_container_width=True)

st.subheader("Order-level drill-down")
show_cols = ["order_id","city","created_ist","hour","hour_band","gmv","discount","delivery_fee","rider_cost","night_store_cost_alloc","contribution_margin","promised_minutes","delivered_minutes","experiment_group"]
st.dataframe(f[show_cols].sort_values("created_ist",ascending=False),use_container_width=True,height=420)
st.caption("Repeat rate is calculated among customers with at least one night order in the filtered data. Use the filters to compare city, week, hour band and experiment group.")
