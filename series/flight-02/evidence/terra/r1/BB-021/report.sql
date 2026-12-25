WITH RECURSIVE
 days(day) AS (SELECT 0 UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day),
 ranked AS (
   SELECT j.*, ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
   FROM jobs j WHERE batch <= :as_of
 ),
 usage AS (
   SELECT d.day, p.project_id, p.account_id,
     COALESCE((SUM(CASE WHEN j.job_id IS NOT NULL AND j.start_s < (d.day+1)*86400
                          AND COALESCE(j.end_s, :end_day*86400) > d.day*86400
       THEN (MIN(COALESCE(j.end_s, :end_day*86400), (d.day+1)*86400) - MAX(j.start_s, d.day*86400)) * j.cents_per_hour
       ELSE 0 END) + 1800) / 3600, 0) AS gross
   FROM days d CROSS JOIN projects p
   LEFT JOIN ranked j ON j.project_id=p.project_id AND j.rn=1 AND j.voided=0
   GROUP BY d.day, p.project_id, p.account_id
 ),
 totals AS (
   SELECT u.*, a.daily_cap, SUM(gross) OVER (PARTITION BY u.account_id, day) AS total
   FROM usage u JOIN accounts a USING(account_id)
 ),
 floors AS (
   SELECT *, CASE WHEN total > daily_cap THEN daily_cap * gross / total ELSE gross END AS base,
          CASE WHEN total > daily_cap THEN daily_cap * gross % total ELSE 0 END AS rem
   FROM totals
 ),
 alloc AS (
   SELECT *, SUM(base) OVER (PARTITION BY account_id, day) AS bases,
          ROW_NUMBER() OVER (PARTITION BY account_id, day ORDER BY rem DESC, project_id) AS rank
   FROM floors
 ),
 charges AS (
   SELECT *, base + CASE WHEN total > daily_cap AND rank <= daily_cap - bases THEN 1 ELSE 0 END AS charge
   FROM alloc
 ),
 daycharges AS (SELECT account_id, day, SUM(charge) AS charge FROM charges GROUP BY account_id, day),
 grants AS (SELECT account_id, day, SUM(cents) AS amount FROM credits GROUP BY account_id, day),
 creditstate(account_id, day, old, middle, fresh, spent) AS (
   SELECT a.account_id, 0, 0, 0, COALESCE(g.amount,0), MIN(COALESCE(g.amount,0), COALESCE(c.charge,0))
   FROM accounts a LEFT JOIN grants g ON g.account_id=a.account_id AND g.day=0
   LEFT JOIN daycharges c ON c.account_id=a.account_id AND c.day=0
   UNION ALL
   SELECT s.account_id, s.day+1,
     MAX(0, s.middle - MAX(0, s.spent-s.old)),
     MAX(0, s.fresh - MAX(0, s.spent-s.old-s.middle)),
     COALESCE(g.amount,0),
     MIN(MAX(0, s.middle - MAX(0, s.spent-s.old)) + MAX(0, s.fresh - MAX(0, s.spent-s.old-s.middle)) + COALESCE(g.amount,0), COALESCE(c.charge,0))
   FROM creditstate s LEFT JOIN grants g ON g.account_id=s.account_id AND g.day=s.day+1
   LEFT JOIN daycharges c ON c.account_id=s.account_id AND c.day=s.day+1
   WHERE s.day+1 < :end_day
 ),
 ordered AS (
   SELECT c.*, COALESCE(SUM(charge) OVER (PARTITION BY c.account_id,c.day ORDER BY project_id ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),0) AS preceding,
          s.spent
   FROM charges c JOIN creditstate s ON s.account_id=c.account_id AND s.day=c.day
 ),
 calculated AS (
   SELECT *, MIN(charge, MAX(0, spent-preceding)) AS credit FROM ordered
 )
SELECT p.project_id, COALESCE(SUM(c.gross),0) AS gross_cents,
       COALESCE(SUM(c.gross-c.charge),0) AS waived_cents,
       COALESCE(SUM(c.credit),0) AS credit_cents,
       COALESCE(SUM(c.charge-c.credit),0) AS due_cents
FROM projects p LEFT JOIN calculated c ON c.project_id=p.project_id AND c.day>=:first_day
GROUP BY p.project_id ORDER BY p.project_id;
