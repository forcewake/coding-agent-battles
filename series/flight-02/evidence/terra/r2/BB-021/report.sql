WITH RECURSIVE
 days(d) AS (SELECT 0 UNION ALL SELECT d+1 FROM days WHERE d+1<:end_day),
 ranked AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) rn FROM jobs WHERE batch<=:as_of),
 gross AS (
  SELECT p.project_id,p.account_id,d.d,
   COALESCE((SUM(CASE WHEN j.job_id IS NOT NULL THEN (MIN(COALESCE(j.end_s,2764800),(d.d+1)*86400)-MAX(j.start_s,d.d*86400))*j.cents_per_hour ELSE 0 END)+1800)/3600,0) g
  FROM projects p CROSS JOIN days d LEFT JOIN ranked j ON j.rn=1 AND j.voided=0 AND j.project_id=p.project_id AND j.start_s<(d.d+1)*86400 AND COALESCE(j.end_s,2764800)>d.d*86400
  GROUP BY p.project_id,p.account_id,d.d
 ), totals AS (SELECT *,SUM(g) OVER (PARTITION BY account_id,d) total FROM gross),
 shares AS (SELECT t.*,a.daily_cap,CASE WHEN total>a.daily_cap THEN a.daily_cap*g/total ELSE g END base,
 CASE WHEN total>a.daily_cap THEN (a.daily_cap*g)%total ELSE 0 END rem FROM totals t JOIN accounts a USING(account_id)),
 alloc AS (SELECT *,SUM(base) OVER (PARTITION BY account_id,d) allocated,ROW_NUMBER() OVER (PARTITION BY account_id,d ORDER BY rem DESC,project_id) pos FROM shares),
 charges AS (SELECT *,base+CASE WHEN total>daily_cap AND pos<=daily_cap-allocated THEN 1 ELSE 0 END charge FROM alloc),
 daily AS (SELECT account_id,d,SUM(charge) charge FROM charges GROUP BY account_id,d),
 grants AS (SELECT account_id,day,SUM(cents) amount FROM credits GROUP BY account_id,day),
 ledger(account_id,d,oldest,older) AS (
  SELECT account_id,-1,0,0 FROM accounts
  UNION ALL
  SELECT l.account_id,l.d+1,
   MAX(0,l.older-MAX(0,COALESCE(x.charge,0)-l.oldest)),
   MAX(0,COALESCE(g.amount,0)-MAX(0,COALESCE(x.charge,0)-l.oldest-l.older))
  FROM ledger l LEFT JOIN daily x ON x.account_id=l.account_id AND x.d=l.d+1
  LEFT JOIN grants g ON g.account_id=l.account_id AND g.day=l.d+1
  WHERE l.d+1<:end_day
 ),
 paid AS (SELECT c.*,MAX(0,MIN(c.charge,l.oldest+l.older+COALESCE(g.amount,0)-COALESCE(SUM(c.charge) OVER (PARTITION BY c.account_id,c.d ORDER BY c.project_id ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),0))) credit
 FROM charges c JOIN ledger l ON l.account_id=c.account_id AND l.d=c.d-1 LEFT JOIN grants g ON g.account_id=c.account_id AND g.day=c.d)
 SELECT project_id,SUM(g) gross_cents,SUM(g-charge) waived_cents,SUM(credit) credit_cents,SUM(charge-credit) due_cents
 FROM paid WHERE d>=:first_day GROUP BY project_id ORDER BY project_id;
