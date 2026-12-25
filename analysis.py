
from pathlib import Path
import json, math
import numpy as np
import pandas as pd
from scipy import stats

CITY_MAP = {
    "mumbai":"Mumbai", "bombay":"Mumbai",
    "bengaluru":"Bengaluru", "bangalore":"Bengaluru", "blr":"Bengaluru",
    "gurugram":"Gurugram", "gurgaon":"Gurugram",
    "hyderabad":"Hyderabad", "hyd":"Hyderabad"
}

def welch_diff_ci(a, b, alpha=0.05):
    a=np.asarray(a,dtype=float); b=np.asarray(b,dtype=float)
    diff=float(a.mean()-b.mean())
    va=float(a.var(ddof=1)); vb=float(b.var(ddof=1))
    se=math.sqrt(va/len(a)+vb/len(b))
    df=(va/len(a)+vb/len(b))**2/((va/len(a))**2/(len(a)-1)+(vb/len(b))**2/(len(b)-1))
    crit=stats.t.ppf(1-alpha/2,df)
    p=float(2*stats.t.sf(abs(diff/se),df))
    return diff, float(diff-crit*se), float(diff+crit*se), p

def run_analysis(data_dir=Path("data"), output_dir=Path("outputs")):
    data_dir, output_dir = Path(data_dir), Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    orders = pd.read_csv(data_dir/"orders.csv")
    customers = pd.read_csv(data_dir/"customers.csv")
    stores = pd.read_csv(data_dir/"stores.csv")
    assignment = pd.read_csv(data_dir/"experiment_assignment.csv")
    rider_costs = pd.read_csv(data_dir/"cost_rider_by_hour.csv")
    cost = json.loads((data_dir/"cost_sheet.json").read_text())

    utc_mask = orders.created_at.astype(str).str.endswith("Z")
    utc = pd.Series(pd.NaT,index=orders.index,dtype="datetime64[ns, UTC]")
    utc.loc[utc_mask] = pd.to_datetime(orders.loc[utc_mask,"created_at"],utc=True)
    utc.loc[~utc_mask] = (pd.to_datetime(orders.loc[~utc_mask,"created_at"])
                          .dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC"))
    orders["created_ist"] = utc.dt.tz_convert("Asia/Kolkata")
    orders["priority"] = orders.source_system.map({"app":0,"legacy_pos":1}).fillna(9)
    dedup = orders.sort_values("priority").drop_duplicates("order_id",keep="first").copy()
    dedup["city_clean"] = dedup.city.astype(str).str.strip().str.lower().map(CITY_MAP)
    launch = pd.Timestamp("2026-09-28 00:00:00",tz="Asia/Kolkata")

    delivered = dedup[(dedup.status=="DELIVERED") & (~dedup.is_test.astype(bool))].copy()
    delivered["hour"] = delivered.created_ist.dt.hour
    delivered["is_night"] = delivered.hour.between(0,3)
    delivered["since_launch"] = delivered.created_ist >= launch

    refunds = dedup[(dedup.status=="REFUNDED") & (~dedup.is_test.astype(bool))].copy()
    refunds["base_id"] = refunds.order_id.str.replace(r"-R$","",regex=True)
    refund_map = refunds.groupby("base_id").gmv.sum()

    post = delivered[delivered.since_launch].copy()
    post["refund_gmv"] = post.order_id.map(refund_map).fillna(0)
    post["net_gmv"] = post.gmv + post.refund_gmv
    post = post.merge(rider_costs,on="hour",how="left",validate="many_to_one")
    post = post.merge(stores[["store_id","city","night_enabled"]].rename(columns={"city":"store_city"}),
                      on="store_id",how="left",validate="many_to_one")
    post["net_revenue"] = cost["gross_margin_on_goods"]*(post.gmv-post.discount)+post.delivery_fee
    post["packaging_cost"] = cost["packaging_cost_per_order"]
    post["pre_store_margin"] = post.net_revenue-post.rider_cost_per_order-post.packaging_cost
    post["night_date"] = post.created_ist.dt.date
    post["week_start"] = post.created_ist.dt.tz_localize(None).dt.to_period("W-SUN").dt.start_time
    post["week"] = pd.to_datetime(post.week_start).dt.strftime("%Y-%m-%d")
    post["hour_band"] = pd.cut(post.hour,[-1,3,7,11,15,19,23],
        labels=["00-03 Night","04-07","08-11","12-15","16-19","20-23"]).astype(str)

    night = post[post.is_night].copy()
    day = post[~post.is_night].copy()
    start_date, end_date = launch.date(), post.created_ist.max().date()
    dates = pd.date_range(start_date,end_date,freq="D").date
    enabled = stores[stores.night_enabled.astype(bool)].copy()
    grid = pd.MultiIndex.from_product([enabled.store_id.tolist(),dates],
        names=["store_id","night_date"]).to_frame(index=False)
    grid = grid.merge(enabled[["store_id","city"]],on="store_id",how="left")
    counts = night.groupby(["store_id","night_date"]).size().rename("order_count").reset_index()
    grid = grid.merge(counts,on=["store_id","night_date"],how="left")
    grid["order_count"] = grid.order_count.fillna(0).astype(int)
    grid["store_cost"] = cost["night_store_cost_per_store_per_night_inr"]
    grid["allocated_cost_per_order"] = np.where(grid.order_count>0,grid.store_cost/grid.order_count,0.0)
    post = post.merge(grid[["store_id","night_date","allocated_cost_per_order"]],
                      on=["store_id","night_date"],how="left")
    post["allocated_cost_per_order"] = post.allocated_cost_per_order.fillna(0)
    post["contribution_margin"] = post.pre_store_margin-post.allocated_cost_per_order
    night = post[post.is_night].copy()
    day = post[~post.is_night].copy()

    refund_map_city = post.groupby("city_clean").net_gmv.sum().sort_values(ascending=False)
    night_store_total = float(grid.store_cost.sum())
    night_cm = float((night.pre_store_margin.sum()-night_store_total)/len(night))
    day_cm = float(day.pre_store_margin.mean())
    city_pre = night.groupby("city_clean").pre_store_margin.sum()
    city_orders = night.groupby("city_clean").size()
    city_cost = grid.groupby("city").store_cost.sum()
    city_cm = ((city_pre-city_cost.reindex(city_pre.index).fillna(0))/city_orders).sort_values()

    ontime_night = float((night.delivered_minutes<=night.promised_minutes).mean())
    ontime_day = float((day.delivered_minutes<=day.promised_minutes).mean())
    aov_night, aov_day = float(night.gmv.mean()), float(day.gmv.mean())
    refund_night = float(abs(night.refund_gmv.sum())/night.gmv.sum())
    refund_day = float(abs(day.refund_gmv.sum())/day.gmv.sum())
    repeat_counts = night.groupby("customer_id").size()
    repeat_rate = float((repeat_counts>=2).mean())

    # Experiment: include every assigned customer, including zero-order customers.
    night_exp = night.merge(assignment[["customer_id","experiment_group"]],
                            on="customer_id",how="left",validate="many_to_one")
    counts_user = night_exp.groupby("customer_id").size().rename("night_orders")
    user = assignment[["customer_id","experiment_group"]].merge(counts_user,on="customer_id",how="left")
    user["night_orders"] = user.night_orders.fillna(0)
    user["night_converter"] = (user.night_orders>0).astype(int)
    user_aov = night_exp.groupby("customer_id").gmv.mean().rename("user_aov")
    user_cm = night_exp.groupby("customer_id").contribution_margin.sum().rename("user_cm")
    user = user.merge(user_aov,on="customer_id",how="left").merge(user_cm,on="customer_id",how="left")
    user["user_cm"] = user.user_cm.fillna(0)
    group = user.groupby("experiment_group").agg(
        assigned_users=("customer_id","size"),
        night_converters=("night_converter","sum"),
        night_orders=("night_orders","sum"),
        orders_per_assigned_user=("night_orders","mean"),
        conversion=("night_converter","mean"),
        cm_per_assigned_user=("user_cm","mean")
    )
    order_group = night_exp.groupby("experiment_group").agg(
        aov=("gmv","mean"), cm_per_order=("contribution_margin","mean"),
        delivery_fee_per_order=("delivery_fee","mean"), order_count=("order_id","size")
    )
    t = user[user.experiment_group=="free_delivery"]
    c = user[user.experiment_group=="control"]
    freq_ci = welch_diff_ci(t.night_orders,c.night_orders)
    conv_diff = float(t.night_converter.mean()-c.night_converter.mean())
    conv_se = math.sqrt(t.night_converter.mean()*(1-t.night_converter.mean())/len(t)
                        + c.night_converter.mean()*(1-c.night_converter.mean())/len(c))
    conv_ci = (conv_diff-1.96*conv_se,conv_diff+1.96*conv_se)
    conv_p = float(2*stats.norm.sf(abs(conv_diff/conv_se)))
    aov_ci = welch_diff_ci(t.loc[t.night_orders>0,"user_aov"],c.loc[c.night_orders>0,"user_aov"])
    cm_user_ci = welch_diff_ci(t.user_cm,c.user_cm)

    # Weekly novelty panel: every assigned user gets a row for each post-launch week.
    night_exp["week_start"] = night_exp.created_ist.dt.tz_localize(None).dt.to_period("W-SUN").dt.start_time
    weekly_orders = night_exp.groupby(["customer_id","week_start"]).size().rename("n").reset_index()
    week_starts = sorted(post.week_start.unique())
    panel = pd.MultiIndex.from_product([assignment.customer_id.tolist(),week_starts],
        names=["customer_id","week_start"]).to_frame(index=False)
    panel = panel.merge(weekly_orders,on=["customer_id","week_start"],how="left").fillna({"n":0})
    panel = panel.merge(assignment[["customer_id","experiment_group"]],on="customer_id",how="left")
    weekly_rows=[]
    for week,frame in panel.groupby("week_start"):
        tr=frame.loc[frame.experiment_group=="free_delivery","n"]
        co=frame.loc[frame.experiment_group=="control","n"]
        weekly_rows.append({"week_start":pd.Timestamp(week).strftime("%Y-%m-%d"),
            "free_delivery_orders_per_assigned_user":tr.mean(),
            "control_orders_per_assigned_user":co.mean(),
            "relative_lift_pct":(tr.mean()/co.mean()-1)*100 if co.mean() else np.nan,
            "p_value":float(stats.ttest_ind(tr,co,equal_var=False).pvalue)})
    weekly_df=pd.DataFrame(weekly_rows)

    # Randomization balance checks using pre-launch orders and city mix.
    pre = delivered[delivered.created_ist<launch].groupby("customer_id").size().rename("pre_orders")
    bal = assignment.merge(customers[["customer_id","city"]],on="customer_id",how="left").merge(pre,on="customer_id",how="left")
    bal["pre_orders"]=bal.pre_orders.fillna(0)
    p_pre=float(stats.ttest_ind(
        bal.loc[bal.experiment_group=="free_delivery","pre_orders"],
        bal.loc[bal.experiment_group=="control","pre_orders"],equal_var=False).pvalue)
    city_p=float(stats.chi2_contingency(pd.crosstab(bal.experiment_group,bal.city))[1])

    # M2 breakdown.
    margin_detail = post.groupby(["hour_band","city_clean"],observed=True).agg(
        orders=("order_id","size"),gmv=("gmv","sum"),
        cm_per_order=("contribution_margin","mean"),
        total_cm=("contribution_margin","sum")).reset_index()
    margin_detail.to_csv(output_dir/"margin_by_hour_city.csv",index=False)
    weekly_df.to_csv(output_dir/"experiment_weekly.csv",index=False)

    # Data quality audit.
    raw_city = orders.city.astype(str).str.strip().str.lower().map(CITY_MAP)
    dedup_city = dedup.city.astype(str).str.strip().str.lower().map(CITY_MAP)
    audit = pd.DataFrame([
        ["Raw order rows",len(orders),"Starting population"],
        ["Duplicate order rows removed",len(orders)-dedup.order_id.nunique(),"Deduplicate by order_id; prefer app row"],
        ["Deduplicated unique order IDs",dedup.order_id.nunique(),"One canonical row retained per order_id"],
        ["Non-test deduplicated rows",int((~dedup.is_test.astype(bool)).sum()),"Exclude unique test orders"],
        ["Unknown customer IDs in raw rows",int((~orders.customer_id.isin(customers.customer_id)).sum()),"All should be flagged is_test=true; verify before exclusion"],
        ["Exact duplicate rows",int(orders.duplicated(subset=[c for c in orders.columns if c not in ["created_ist","priority"]]).sum()),"Subset of duplicate order rows"],
        ["UTC-stamped raw rows",int(utc_mask.sum()),"Convert Z timestamps from UTC to IST"],
        ["Non-canonical city rows (raw)",int(raw_city.ne(orders.city).sum()),"Trim and map aliases to four canonical cities"],
        ["Non-canonical city rows (dedup)",int(dedup_city.ne(dedup.city).sum()),"Unique order rows affected after dedup"],
        ["Unique test orders excluded",int(dedup.is_test.astype(bool).sum()),"Exclude is_test=true"],
        ["Refund rows after dedup",len(refunds),"Link negative rows to delivered order using -R suffix"],
        ["Unmatched refund rows",int((~refunds.base_id.isin(delivered.order_id)).sum()),"All refunds should link to delivered orders"],
        ["Cancelled rows excluded",int(((dedup.status=="CANCELLED") & (~dedup.is_test.astype(bool))).sum()),"Exclude from delivered population"],
        ["Delivered rows missing delivered_minutes",int(delivered.delivered_minutes.isna().sum()),"No missing values among delivered orders"]
    ],columns=["issue","rows","fix_or_check"])
    audit.to_csv(output_dir/"data_quality_audit.csv",index=False)

    lift=(group.loc["free_delivery","orders_per_assigned_user"]/group.loc["control","orders_per_assigned_user"]-1)*100
    city_answer=f"{city_cm.index[0]}: ₹{city_cm.iloc[0]:.2f}/order"
    answers = pd.DataFrame([
        ["Q1","Delivered orders after cleaning",f"{len(delivered):,}","SELECT COUNT(*) FROM clean_delivered;"],
        ["Q2","Net GMV by city", "; ".join(f"{k}: ₹{v:,.2f}" for k,v in refund_map_city.items()),"SELECT city_clean, SUM(net_gmv) FROM since_launch GROUP BY 1 ORDER BY 2 DESC;"],
        ["Q3","Night order share",f"{len(night)/len(post)*100:.2f}%","SELECT 100.0*COUNT(*) FILTER (WHERE is_night)/COUNT(*) FROM since_launch;"],
        ["Q4","Night/day AOV",f"Night ₹{aov_night:.2f}; Day ₹{aov_day:.2f}","SELECT is_night, AVG(gmv) FROM since_launch GROUP BY 1;"],
        ["Q5","Night/day on-time",f"Night {ontime_night*100:.2f}%; Day {ontime_day*100:.2f}%","SELECT is_night, AVG((delivered_minutes<=promised_minutes)::int) FROM since_launch GROUP BY 1;"],
        ["Q6","Night/day contribution margin",f"Night ₹{night_cm:.2f}; Day ₹{day_cm:.2f}","SELECT 'Night',(SUM(pre_store_margin)-(SELECT SUM(store_cost) FROM night_store_nights))/COUNT(*) FROM since_launch WHERE is_night UNION ALL SELECT 'Day',AVG(pre_store_margin) FROM since_launch WHERE NOT is_night;"],
        ["Q7","Worst city night margin",city_answer,"WITH night_margin AS (SELECT city_clean,SUM(pre_store_margin) pre_store_total,COUNT(*) night_orders FROM since_launch WHERE is_night GROUP BY 1), city_cost AS (SELECT city,SUM(store_cost) store_cost_total FROM night_store_nights GROUP BY 1) SELECT m.city_clean,(m.pre_store_total-COALESCE(c.store_cost_total,0))/m.night_orders FROM night_margin m LEFT JOIN city_cost c ON c.city=m.city_clean ORDER BY 2 ASC LIMIT 1;"],
        ["Q8","Night repeat rate",f"{repeat_rate*100:.2f}%","SELECT 100.0*COUNT(*) FILTER (WHERE n>=2)/COUNT(*) FROM (SELECT customer_id,COUNT(*) n FROM night_orders GROUP BY 1) x;"],
        ["Q9","Night/day refund rate",f"Night {refund_night*100:.2f}%; Day {refund_day*100:.2f}%","SELECT is_night, 100.0*ABS(SUM(refund_gmv))/SUM(gmv) FROM since_launch GROUP BY 1;"],
        ["Q10","Duplicate order rows removed",f"{len(orders)-dedup.order_id.nunique():,}","SELECT COUNT(*)-COUNT(DISTINCT order_id) FROM raw_orders;"],
        ["Q11","Raw UTC timestamp rows",f"{int(utc_mask.sum()):,}","SELECT COUNT(*) FROM raw_orders WHERE RIGHT(created_at,1)='Z';"],
        ["Q12","Night orders per assigned user",f"Free {group.loc['free_delivery','orders_per_assigned_user']:.4f}; Control {group.loc['control','orders_per_assigned_user']:.4f}; lift {lift:.2f}%","WITH per_user AS (SELECT a.customer_id,a.experiment_group,COUNT(o.order_id) AS night_orders FROM experiment_assignment a LEFT JOIN since_launch o ON o.customer_id=a.customer_id AND o.is_night GROUP BY 1,2), rates AS (SELECT experiment_group,AVG(night_orders::numeric) AS orders_per_assigned_user FROM per_user GROUP BY 1) SELECT MAX(orders_per_assigned_user) FILTER (WHERE experiment_group='free_delivery') AS free_delivery_orders_per_user,MAX(orders_per_assigned_user) FILTER (WHERE experiment_group='control') AS control_orders_per_user,100.0*(MAX(orders_per_assigned_user) FILTER (WHERE experiment_group='free_delivery')/MAX(orders_per_assigned_user) FILTER (WHERE experiment_group='control')-1) AS lift_pct FROM rates;"]
    ],columns=["question","metric","answer","query"])
    answers.to_csv(output_dir/"answer_table.csv",index=False)

    # Dashboard data with all required filter dimensions.
    dashboard = post.merge(assignment[["customer_id","experiment_group"]],on="customer_id",how="left")
    dashboard = dashboard.drop(columns=["city","store_city"],errors="ignore")
    dashboard = dashboard.rename(columns={"city_clean":"city","rider_cost_per_order":"rider_cost",
        "allocated_cost_per_order":"night_store_cost_alloc"})
    dashboard["on_time"] = dashboard.delivered_minutes<=dashboard.promised_minutes
    keep=["order_id","customer_id","store_id","city","created_ist","week","hour","hour_band","is_night",
          "gmv","net_gmv","refund_gmv","discount","delivery_fee","net_revenue","rider_cost",
          "packaging_cost","night_store_cost_alloc","contribution_margin","promised_minutes",
          "delivered_minutes","on_time","experiment_group"]
    dashboard[keep].to_csv(output_dir/"dashboard_orders.csv",index=False)

    summary = {
        "clean_delivered_all_weeks":int(len(delivered)),
        "since_launch_delivered":int(len(post)),
        "night_orders":int(len(night)),
        "night_cm_per_order":night_cm,
        "day_cm_per_order":day_cm,
        "night_store_cost_total":night_store_total,
        "zero_order_store_nights":int((grid.order_count==0).sum()),
        "experiment":{
            "free_delivery_users":int(group.loc["free_delivery","assigned_users"]),
            "control_users":int(group.loc["control","assigned_users"]),
            "free_delivery_orders_per_user":float(group.loc["free_delivery","orders_per_assigned_user"]),
            "control_orders_per_user":float(group.loc["control","orders_per_assigned_user"]),
            "lift_pct":float(lift),
            "frequency_diff_ci95":[freq_ci[1],freq_ci[2]],
            "frequency_p_value":freq_ci[3],
            "conversion_diff":conv_diff,
            "conversion_ci95":list(conv_ci),
            "conversion_p_value":conv_p,
            "aov_diff_ci95":[aov_ci[1],aov_ci[2]],
            "aov_p_value":aov_ci[3],
            "cm_per_assigned_user_diff_ci95":[cm_user_ci[1],cm_user_ci[2]],
            "cm_per_assigned_user_p_value":cm_user_ci[3],
            "prelaunch_balance_p_value":p_pre,
            "city_balance_p_value":city_p
        }
    }
    (output_dir/"summary.json").write_text(json.dumps(summary,indent=2))
    return {"answer_table":answers,"data_quality":audit,"margin_by_hour_city":margin_detail,
            "experiment_weekly":weekly_df,"summary":summary}

if __name__=="__main__":
    result=run_analysis()
    print(result["answer_table"].to_string(index=False))
