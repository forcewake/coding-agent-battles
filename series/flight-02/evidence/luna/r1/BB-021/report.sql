WITH RECURSIVE
latest AS (SELECT job_id,project_id,start_s,end_s,cents_per_hour,voided,ROW_NUMBER() OVER(PARTITION BY job_id ORDER BY batch DESC,revision DESC) rn FROM jobs WHERE batch<=:as_of),
days(day) AS (SELECT 0 UNION ALL SELECT day+1 FROM days WHERE day+1<:end_day),
segments AS (SELECT j.project_id,d.day,SUM((MIN(COALESCE(j.end_s,(d.day+1)*86400),(d.day+1)*86400)-MAX(j.start_s,d.day*86400))*j.cents_per_hour) numerator FROM latest j JOIN days d ON j.start_s<(d.day+1)*86400 AND COALESCE(j.end_s,(d.day+1)*86400)>d.day*86400 WHERE j.rn=1 AND j.voided=0 GROUP BY j.project_id,d.day),
project_days AS (SELECT p.project_id,p.account_id,d.day,COALESCE((s.numerator+1800)/3600,0) gross FROM projects p CROSS JOIN days d LEFT JOIN segments s ON s.project_id=p.project_id AND s.day=d.day),
account_days AS (SELECT p.account_id,p.day,a.daily_cap,SUM(p.gross) total_gross FROM project_days p JOIN accounts a USING(account_id) GROUP BY p.account_id,p.day),
cap_rows AS (SELECT p.project_id,p.account_id,p.day,p.gross,a.total_gross,a.daily_cap,a.total_gross>a.daily_cap capped FROM project_days p JOIN account_days a USING(account_id,day)),
alloc_walk(account_id,day,project_id,gross,total_gross,cap,bit,rem,quotient) AS (SELECT account_id,day,project_id,gross,total_gross,daily_cap,30,0,0 FROM cap_rows WHERE capped UNION ALL SELECT account_id,day,project_id,gross,total_gross,cap,bit-1,(rem*2+CASE WHEN ((cap>>bit)&1)=1 THEN gross ELSE 0 END)%total_gross,quotient*2+(rem*2+CASE WHEN ((cap>>bit)&1)=1 THEN gross ELSE 0 END)/total_gross FROM alloc_walk WHERE bit>=0),
floors AS (SELECT project_id,account_id,day,gross,gross base_charge,0 remainder,total_gross,daily_cap FROM cap_rows WHERE NOT capped UNION ALL SELECT project_id,account_id,day,gross,quotient,rem,total_gross,cap FROM alloc_walk WHERE bit=-1),
ranked AS (SELECT *,ROW_NUMBER() OVER(PARTITION BY account_id,day ORDER BY remainder DESC,project_id) rn,SUM(base_charge) OVER(PARTITION BY account_id,day) floors_sum FROM floors),
charges AS (SELECT project_id,account_id,day,gross,base_charge+CASE WHEN total_gross>daily_cap AND rn<=daily_cap-floors_sum THEN 1 ELSE 0 END charge FROM ranked),
charge_days AS (SELECT account_id,day,SUM(charge) amount FROM charges GROUP BY account_id,day),
grant_days AS (SELECT account_id,day,SUM(cents) amount FROM credits GROUP BY account_id,day),
account_calendar AS (SELECT a.account_id,d.day,COALESCE(c.amount,0) charge,COALESCE(g.amount,0) grant FROM accounts a CROSS JOIN days d LEFT JOIN charge_days c USING(account_id,day) LEFT JOIN grant_days g USING(account_id,day)),
credit_walk(account_id,day,charge,grant,b0,b1,spent) AS (
 SELECT account_id,day,charge,grant,0,0,MIN(charge,grant) FROM account_calendar WHERE day=0
 UNION ALL
 SELECT n.account_id,n.day,n.charge,n.grant,
        MAX(0,w.b1-MIN(w.b1,MAX(0,w.charge-w.b0))),
        MAX(0,w.grant-MIN(w.grant,MAX(0,w.charge-w.b0-w.b1))),
        MIN(n.charge,
            MAX(0,w.b1-MIN(w.b1,MAX(0,w.charge-w.b0)))+
            MAX(0,w.grant-MIN(w.grant,MAX(0,w.charge-w.b0-w.b1)))+n.grant)
 FROM credit_walk w JOIN account_calendar n ON n.account_id=w.account_id AND n.day=w.day+1),
project_prefix AS (SELECT c.*,cw.spent day_credit,SUM(c.charge) OVER(PARTITION BY c.account_id,c.day ORDER BY c.project_id ROWS UNBOUNDED PRECEDING) prefix_charge FROM charges c JOIN credit_walk cw USING(account_id,day)),
project_credit AS (SELECT project_id,day,gross,charge,MIN(charge,MAX(0,day_credit-(prefix_charge-charge))) credit FROM project_prefix)
SELECT p.project_id,
 COALESCE(SUM(CASE WHEN pc.day>=:first_day AND pc.day<:end_day THEN pc.gross ELSE 0 END),0) gross_cents,
 COALESCE(SUM(CASE WHEN pc.day>=:first_day AND pc.day<:end_day THEN pc.gross-pc.charge ELSE 0 END),0) waived_cents,
 COALESCE(SUM(CASE WHEN pc.day>=:first_day AND pc.day<:end_day THEN pc.credit ELSE 0 END),0) credit_cents,
 COALESCE(SUM(CASE WHEN pc.day>=:first_day AND pc.day<:end_day THEN pc.charge-pc.credit ELSE 0 END),0) due_cents
FROM projects p LEFT JOIN project_credit pc USING(project_id) GROUP BY p.project_id ORDER BY p.project_id;
