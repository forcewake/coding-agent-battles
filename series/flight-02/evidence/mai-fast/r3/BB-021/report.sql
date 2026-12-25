WITH RECURSIVE
ranked_jobs AS (
  SELECT j.* FROM (
    SELECT j.*,ROW_NUMBER() OVER(PARTITION BY job_id ORDER BY batch DESC,revision DESC) rn
    FROM jobs j WHERE batch<=:as_of
  ) j WHERE rn=1 AND voided=0
),
days(d) AS (
  SELECT 0 UNION ALL SELECT d+1 FROM days WHERE d+1<32
),
project_days AS (
  SELECT p.project_id,p.account_id,d.d day FROM projects p CROSS JOIN days d
),
usage_raw AS (
  SELECT pd.project_id,pd.day,
    SUM((MIN(COALESCE(j.end_s,2764800),(pd.day+1)*86400)
        -MAX(j.start_s,pd.day*86400))*j.cents_per_hour) usage_units
  FROM project_days pd JOIN ranked_jobs j ON j.project_id=pd.project_id
  WHERE j.start_s<(pd.day+1)*86400
    AND COALESCE(j.end_s,2764800)>pd.day*86400
  GROUP BY pd.project_id,pd.day
),
project_gross AS (
  SELECT pd.project_id,pd.account_id,pd.day,
    (COALESCE(ur.usage_units,0)+1800)/3600 gross
  FROM project_days pd
  LEFT JOIN usage_raw ur ON ur.project_id=pd.project_id AND ur.day=pd.day
),
account_gross AS (
  SELECT account_id,day,SUM(gross) gross FROM project_gross GROUP BY account_id,day
),
cap_alloc AS (
  SELECT pg.project_id,pg.account_id,pg.day,pg.gross,
    ag.gross account_gross,a.daily_cap,
    CASE WHEN ag.gross>a.daily_cap THEN (a.daily_cap*pg.gross)/ag.gross ELSE pg.gross END base_charge,
    CASE WHEN ag.gross>a.daily_cap THEN (a.daily_cap*pg.gross)%ag.gross ELSE 0 END remainder
  FROM project_gross pg
  JOIN account_gross ag ON ag.account_id=pg.account_id AND ag.day=pg.day
  JOIN accounts a ON a.account_id=pg.account_id
),
cap_remaining AS (
  SELECT c.*,
    CASE WHEN account_gross>daily_cap
         THEN daily_cap-SUM(base_charge) OVER(PARTITION BY account_id,day)
         ELSE 0 END remaining
  FROM cap_alloc c
),
cap_ranked AS (
  SELECT c.*,ROW_NUMBER() OVER(PARTITION BY account_id,day
    ORDER BY remainder DESC,project_id ASC) rn
  FROM cap_remaining c
),
daily_charge AS (
  SELECT project_id,account_id,day,gross,
    CASE WHEN account_gross>daily_cap AND remaining>0 AND rn<=remaining
         THEN base_charge+1 ELSE base_charge END charge,
    CASE WHEN account_gross>daily_cap
         THEN gross-CASE WHEN remaining>0 AND rn<=remaining
                         THEN base_charge+1 ELSE base_charge END
         ELSE 0 END waived
  FROM cap_ranked
),
account_charge_day AS (
  SELECT account_id,day,SUM(charge) charge FROM daily_charge GROUP BY account_id,day
),
grant_day AS (
  SELECT account_id,day,SUM(cents) cents FROM credits GROUP BY account_id,day
),
credit_state(account_id,day,old_bucket,middle_bucket,newest_bucket,
             charge_total,credit_used,remaining_middle,remaining_newest) AS (
  SELECT a.account_id,0,0,0,COALESCE(g.cents,0),COALESCE(ac.charge,0),
    CASE WHEN COALESCE(g.cents,0)<COALESCE(ac.charge,0)
         THEN COALESCE(g.cents,0) ELSE COALESCE(ac.charge,0) END,
    0,
    CASE WHEN COALESCE(g.cents,0)>COALESCE(ac.charge,0)
         THEN COALESCE(g.cents,0)-COALESCE(ac.charge,0) ELSE 0 END
  FROM accounts a
  LEFT JOIN grant_day g ON g.account_id=a.account_id AND g.day=0
  LEFT JOIN account_charge_day ac ON ac.account_id=a.account_id AND ac.day=0

  UNION ALL

  SELECT s.account_id,s.day+1,
    s.remaining_middle,
    s.remaining_newest,
    COALESCE(g.cents,0),
    COALESCE(ac.charge,0),
    CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
         THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
         ELSE COALESCE(ac.charge,0) END,
    CASE
      WHEN s.remaining_newest >
        (CASE WHEN
          (CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
                THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
                ELSE COALESCE(ac.charge,0) END) > s.remaining_middle
          THEN (CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
                     THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
                     ELSE COALESCE(ac.charge,0) END)-s.remaining_middle
          ELSE 0 END)
      THEN s.remaining_newest-
        (CASE WHEN
          (CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
                THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
                ELSE COALESCE(ac.charge,0) END) > s.remaining_middle
          THEN (CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
                     THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
                     ELSE COALESCE(ac.charge,0) END)-s.remaining_middle
          ELSE 0 END)
      ELSE 0
    END,
    CASE
      WHEN COALESCE(g.cents,0) >
        (CASE WHEN
          ((CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
                 THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
                 ELSE COALESCE(ac.charge,0) END)-s.remaining_middle) > s.remaining_newest
          THEN ((CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
                      THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
                      ELSE COALESCE(ac.charge,0) END)-s.remaining_middle)-s.remaining_newest
          ELSE 0 END)
      THEN COALESCE(g.cents,0)-
        (CASE WHEN
          ((CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
                 THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
                 ELSE COALESCE(ac.charge,0) END)-s.remaining_middle) > s.remaining_newest
          THEN ((CASE WHEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)<COALESCE(ac.charge,0)
                      THEN s.remaining_middle+s.remaining_newest+COALESCE(g.cents,0)
                      ELSE COALESCE(ac.charge,0) END)-s.remaining_middle)-s.remaining_newest
          ELSE 0 END)
      ELSE 0
    END
  FROM credit_state s
  LEFT JOIN grant_day g ON g.account_id=s.account_id AND g.day=s.day+1
  LEFT JOIN account_charge_day ac ON ac.account_id=s.account_id AND ac.day=s.day+1
  WHERE s.day+1<=31
),
project_credit_base AS (
  SELECT dc.project_id,dc.account_id,dc.day,dc.charge,
    cs.old_bucket+cs.middle_bucket+cs.newest_bucket available,
    SUM(dc.charge) OVER(PARTITION BY dc.account_id,dc.day
      ORDER BY dc.project_id ROWS UNBOUNDED PRECEDING)-dc.charge prior_charge
  FROM daily_charge dc
  JOIN credit_state cs ON cs.account_id=dc.account_id AND cs.day=dc.day
),
project_credit AS (
  SELECT project_id,account_id,day,charge,
    CASE WHEN available-prior_charge<=0 THEN 0
         WHEN available-prior_charge<charge THEN available-prior_charge
         ELSE charge END credit,
    CASE WHEN available-prior_charge<=0 THEN charge
         WHEN available-prior_charge<charge THEN charge-(available-prior_charge)
         ELSE 0 END due
  FROM project_credit_base
),
gross_period AS (
  SELECT project_id,SUM(gross) gross_cents FROM project_gross
  WHERE day>=:first_day AND day<:end_day GROUP BY project_id
),
waived_period AS (
  SELECT project_id,SUM(waived) waived_cents FROM daily_charge
  WHERE day>=:first_day AND day<:end_day GROUP BY project_id
),
credit_period AS (
  SELECT project_id,SUM(credit) credit_cents FROM project_credit
  WHERE day>=:first_day AND day<:end_day GROUP BY project_id
),
due_period AS (
  SELECT project_id,SUM(due) due_cents FROM project_credit
  WHERE day>=:first_day AND day<:end_day GROUP BY project_id
)
SELECT p.project_id,
  COALESCE(g.gross_cents,0) gross_cents,
  COALESCE(w.waived_cents,0) waived_cents,
  COALESCE(c.credit_cents,0) credit_cents,
  COALESCE(d.due_cents,0) due_cents
FROM projects p
LEFT JOIN gross_period g ON g.project_id=p.project_id
LEFT JOIN waived_period w ON w.project_id=p.project_id
LEFT JOIN credit_period c ON c.project_id=p.project_id
LEFT JOIN due_period d ON d.project_id=p.project_id
ORDER BY p.project_id;
