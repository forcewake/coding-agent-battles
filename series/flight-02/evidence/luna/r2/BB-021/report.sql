WITH RECURSIVE
cal(day) AS (SELECT 0 UNION ALL SELECT day+1 FROM cal WHERE day+1<:end_day),
ranked AS (SELECT j.*,ROW_NUMBER() OVER(PARTITION BY job_id ORDER BY batch DESC,revision DESC) rn FROM jobs j WHERE batch<=:as_of),
segments AS (
 SELECT p.project_id,p.account_id,c.day,SUM((MIN(COALESCE(j.end_s,(c.day+1)*86400),(c.day+1)*86400)-MAX(j.start_s,c.day*86400))*j.cents_per_hour) n
 FROM ranked j JOIN projects p ON p.project_id=j.project_id CROSS JOIN cal c
 WHERE j.rn=1 AND j.voided=0 AND j.start_s<(c.day+1)*86400 AND (j.end_s IS NULL OR j.end_s>c.day*86400)
 GROUP BY p.project_id,p.account_id,c.day),
gross AS (SELECT project_id,account_id,day,(n+1800)/3600 gross FROM segments),
allpd AS (SELECT p.project_id,p.account_id,c.day,COALESCE(g.gross,0) gross FROM projects p CROSS JOIN cal c LEFT JOIN gross g ON g.project_id=p.project_id AND g.day=c.day),
acct AS (SELECT a.account_id,c.day,a.daily_cap,SUM(x.gross) total FROM accounts a CROSS JOIN cal c JOIN allpd x ON x.account_id=a.account_id AND x.day=c.day GROUP BY a.account_id,c.day),
raw AS (SELECT x.*,a.daily_cap,a.total FROM allpd x JOIN acct a ON a.account_id=x.account_id AND a.day=x.day),
mul(account_id,day,project_id,bit,a,b,m,rem,q) AS (
 SELECT account_id,day,project_id,30,daily_cap,gross,total,0,0 FROM raw WHERE total>daily_cap
 UNION ALL
 SELECT account_id,day,project_id,bit-1,a,b,m,
        (rem*2+((a>>bit)&1)*b)%m,
        q*2+(rem*2+((a>>bit)&1)*b)/m
 FROM mul WHERE bit>=0),
scaled0 AS (SELECT r.project_id,r.account_id,r.day,r.gross,
 CASE WHEN r.total>r.daily_cap THEN m.q ELSE r.gross END base,
 CASE WHEN r.total>r.daily_cap THEN m.rem ELSE 0 END rem,
 r.daily_cap,r.total
 FROM raw r LEFT JOIN mul m ON m.account_id=r.account_id AND m.day=r.day AND m.project_id=r.project_id AND m.bit=-1),
scaled AS (SELECT *,CASE WHEN total>daily_cap THEN daily_cap-SUM(base) OVER(PARTITION BY account_id,day) ELSE 0 END extra,
 ROW_NUMBER() OVER(PARTITION BY account_id,day ORDER BY rem DESC,project_id) rn FROM scaled0),
charge AS (SELECT project_id,account_id,day,gross,base+CASE WHEN rn<=extra THEN 1 ELSE 0 END paid FROM scaled),
paidday AS (SELECT account_id,day,SUM(paid) total_paid FROM charge GROUP BY account_id,day),
bal(account_id,day,b0,b1,b2) AS (
 SELECT a.account_id,0,COALESCE((SELECT SUM(cents) FROM credits z WHERE z.account_id=a.account_id AND z.day=0),0),0,0 FROM accounts a
 UNION ALL
 SELECT b.account_id,b.day+1,COALESCE((SELECT SUM(z.cents) FROM credits z WHERE z.account_id=b.account_id AND z.day=b.day+1),0),
 MAX(0,b.b0-MAX(0,MIN(COALESCE(pd.total_paid,0),b.b0+b.b1+b.b2)-b.b2-b.b1)),
 MAX(0,b.b1-MAX(0,MIN(COALESCE(pd.total_paid,0),b.b0+b.b1+b.b2)-b.b2))
 FROM bal b LEFT JOIN paidday pd ON pd.account_id=b.account_id AND pd.day=b.day WHERE b.day+1<:end_day),
spend AS (SELECT q.*,b.b0+b.b1+b.b2 avail,
 MIN(q.paid,MAX(0,b.b0+b.b1+b.b2-COALESCE((SELECT SUM(q2.paid) FROM charge q2 WHERE q2.account_id=q.account_id AND q2.day=q.day AND q2.project_id<q.project_id),0))) used
 FROM charge q JOIN bal b ON b.account_id=q.account_id AND b.day=q.day)
SELECT p.project_id,
 COALESCE(SUM(CASE WHEN s.day>=:first_day THEN s.gross ELSE 0 END),0) gross_cents,
 COALESCE(SUM(CASE WHEN s.day>=:first_day THEN s.gross-s.paid ELSE 0 END),0) waived_cents,
 COALESCE(SUM(CASE WHEN s.day>=:first_day THEN s.used ELSE 0 END),0) credit_cents,
 COALESCE(SUM(CASE WHEN s.day>=:first_day THEN s.paid-s.used ELSE 0 END),0) due_cents
FROM projects p LEFT JOIN spend s ON s.project_id=p.project_id GROUP BY p.project_id ORDER BY p.project_id;
