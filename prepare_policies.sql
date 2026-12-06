CREATE TABLE fre_mtpl2_freq (
    idpol      numeric,
    claimnb    numeric,
    exposure   numeric,
    area       text,
    vehpower   numeric,
    vehage     numeric,
    drivage    numeric,
    bonusmalus numeric,
    vehbrand   text,
    vehgas     text,
    density    numeric,
    region     text
);

CREATE TABLE fre_mtpl2_sev (
    idpol       numeric,
    claimamount numeric
);
-- Import the frequency and severity CSVs into the tables above


-- Build the policy-level dataset for export
CREATE OR REPLACE VIEW fre_mtpl2_policies AS
WITH damage_per_contract AS ( --create cte
    SELECT idpol, COUNT(*) AS damages, SUM(claimamount) AS claimtotal
    FROM fre_mtpl2_sev
    GROUP BY idpol
)
SELECT fmf.*,
       COALESCE(dpc.damages, 0) AS recorded_claim_count,
       COALESCE(dpc.claimtotal, 0) AS recorded_claim_amount
FROM fre_mtpl2_freq AS fmf
LEFT JOIN damage_per_contract AS dpc
    ON fmf.idpol = dpc.idpol;


--Data quality checks

-- Check that the view contains one row per policy.
SELECT
    COUNT(*) AS policy_rows,
    COUNT(DISTINCT idpol) AS distinct_policy_ids
FROM fre_mtpl2_policies;
-- Expected: 678013 rows, 678013 distinct IDs.

-- Compare the reported claim count with the number of matched claim records.
SELECT
    COUNT(*) FILTER (WHERE claimnb <> recorded_claim_count) AS total_mismatches, 
    COUNT(*) FILTER (WHERE claimnb > 0 AND recorded_claim_count = 0) AS reported_without_records,
    COUNT(*) FILTER (WHERE recorded_claim_count > 0 AND claimnb <> recorded_claim_count) AS mismatches_with_records
FROM fre_mtpl2_policies;
-- Expected: 9117 total = 9116 without records + 1 with records.

--count claims not contained in the policies dataset
SELECT COUNT(*), COUNT(DISTINCT fms.idpol)  --195  6
FROM fre_mtpl2_sev fms 
LEFT JOIN fre_mtpl2_freq fmf 
	ON fms.idpol = fmf.idpol 
WHERE fmf.idpol IS NULL;

--check for exposure leq 0 
SELECT MAX(fmf.exposure ), -- 2.01 
MIN(fmf.exposure),  --0.00273
count(*) FILTER (WHERE fmf.exposure IS NULL) AS "null", --0
count(*) FILTER (WHERE fmf.exposure <= 0) AS "<=0",  --0
COUNT(*) FILTER (WHERE exposure > 1) AS exposure_over_one --1224
FROM fre_mtpl2_freq fmf;

--check max, min and for values leq 0
SELECT MAX(fms.claimamount ), --4075400
MIN(fms.claimamount ), --1
COUNT(*) FILTER(WHERE fms.claimamount <= 0 ), --0
COUNT(*) FILTER(WHERE fms.claimamount IS NULL ) --0
FROM fre_mtpl2_sev fms; 

SELECT 
PERCENTILE_DISC(0.5) WITHIN GROUP (ORDER BY fms.claimamount) AS median, --1172
PERCENTILE_DISC(0.99) WITHIN GROUP (ORDER BY fms.claimamount) AS p99_amount --16798
FROM fre_mtpl2_sev fms;

-- Claims at or above P99 account for 37.95% of the total claim amount
WITH p99 AS (
	SELECT PERCENTILE_DISC(0.99) WITHIN GROUP (ORDER BY fms.claimamount) AS p99_amount
	FROM fre_mtpl2_sev fms 
)
SELECT SUM(claimamount) filter(WHERE claimamount >= p99_amount) AS total_claims_over_p99, --23038549
SUM(claimamount) filter(WHERE claimamount >= p99_amount) / SUM(claimamount) AS p_of_total_claims --0.3795
FROM fre_mtpl2_sev fms 
CROSS JOIN p99;

