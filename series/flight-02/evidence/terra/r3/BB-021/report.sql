WITH RECURSIVE
 days(day) AS (SELECT 0 UNION ALL SELECT day+1 FROM days WHERE day+1 < :end_day),
 ranked AS (
   SELECT j.*, ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
   FROM jobs j WHERE batch <= :as_of
 ),
 usage AS (
   SELECT j.project_id, d.day,
          (SUM((MIN(COALESCE(j.end_s, :end_day*86400), (d.day+1)*86400) - MAX(j.start_s, d.day*86400)) * j.cents_per_hour) + 1800) / 3600 AS gross
   FROM ranked j JOIN days d ON j.start_s < (d.day+1)*86400 AND COALESCE(j.end_s, :end_day*86400) > d.day*86400
   WHERE j.rn=1 AND j.voided=0 GROUP BY j.project_id, d.day
 ),
 gross AS (
   SELECT p.project_id, p.account_id, d.day, COALESCE(u.gross,0) AS gross, a.daily_cap
   FROM projects p JOIN accounts a ON a.account_id=p.account_id CROSS JOIN days d
   LEFT JOIN usage u ON u.project_id=p.project_id AND u.day=d.day
 ),
 totals AS (
   SELECT *, SUM(gross) OVER (PARTITION BY account_id,day) AS account_gross FROM gross
 ),
 floors AS (
   SELECT *, CASE WHEN account_gross > daily_cap THEN daily_cap*gross/account_gross ELSE gross END AS floor_charge,
          CASE WHEN account_gross > daily_cap THEN daily_cap*gross%account_gross ELSE 0 END AS rem
   FROM totals
 ),
 allocation AS (
   SELECT *, SUM(floor_charge) OVER (PARTITION BY account_id,day) AS sum_floor,
          ROW_NUMBER() OVER (PARTITION BY account_id,day ORDER BY rem DESC,project_id) AS rank_rem
   FROM floors
 ),
 charged AS (
   SELECT *, floor_charge + CASE WHEN account_gross > daily_cap AND rank_rem <= daily_cap-sum_floor THEN 1 ELSE 0 END AS charge
   FROM allocation
 ),
 daily AS (
   SELECT a.account_id,d.day,COALESCE((SELECT SUM(c.charge) FROM charged c WHERE c.account_id=a.account_id AND c.day=d.day),0) AS charge,
          COALESCE((SELECT SUM(cr.cents) FROM credits cr WHERE cr.account_id=a.account_id AND cr.day=d.day),0) AS grant_amount
   FROM accounts a CROSS JOIN days d
 ),
 balances(account_id,day,new_left,old_left,credit_used) AS (
   SELECT account_id,day, MAX(0,grant_amount-charge),0,MIN(grant_amount,charge) FROM daily WHERE day=0
   UNION ALL
   SELECT d.account_id,d.day,
          MAX(0,d.grant_amount-MAX(0,d.charge-b.old_left-b.new_left)),
          MAX(0,b.new_left-MAX(0,d.charge-b.old_left)),
          MIN(d.charge,b.old_left+b.new_left+d.grant_amount)
   FROM balances b JOIN daily d ON d.account_id=b.account_id AND d.day=b.day+1
 ),
 ordered AS (
   SELECT c.*, b.credit_used,
          COALESCE(SUM(c.charge) OVER (PARTITION BY c.account_id,c.day ORDER BY c.project_id ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),0) AS prior_charge
   FROM charged c JOIN balances b ON b.account_id=c.account_id AND b.day=c.day
 ),
 applied AS (
   SELECT *, MIN(charge,MAX(0,credit_used-prior_charge)) AS credit FROM ordered
 )
SELECT p.project_id, COALESCE(SUM(x.gross),0) AS gross_cents,
       COALESCE(SUM(x.gross-x.charge),0) AS waived_cents,
       COALESCE(SUM(x.credit),0) AS credit_cents,
       COALESCE(SUM(x.charge-x.credit),0) AS due_cents
FROM projects p LEFT JOIN applied x ON x.project_id=p.project_id AND x.day>=:first_day AND x.day<:end_day
GROUP BY p.project_id ORDER BY p.project_id;
