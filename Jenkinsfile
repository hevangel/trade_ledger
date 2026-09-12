// =============================================================================
// Nightly market-data refresh pipeline for Trade History.
//
// Refreshes data/market.duckdb (held-symbol prices, profiles, dividends,
// splits, financials, earnings, implied-vol snapshots, FX + benchmark
// symbols) so the Viz/Research tabs always reflect the latest closes.
//
// Runs on the sidonia Jenkins CONTAINER (built-in node), which has no
// Python/uv - the same layout as the knowledge-base and portfolio-dashboard
// nightlies. Each stage shells out to the self-contained
// `market-refresh` Docker service (see Dockerfile / docker-compose.yml), and
// the repo is bind-mounted into the Jenkins container at
// /work/chanmainvest/trade_history (host B:\). `customWorkspace` pins every
// sh step there so `docker compose run` picks up docker-compose.yml + .env
// (WORKSPACE_DIR_HOST) without an explicit cd.
//
// Schedule: 04:30 local time, daily - staggered 30 min after the
// portfolio-dashboard job (03:30), which itself follows knowledge-base-nightly
// (03:00). Keep the job-level Build periodically trigger in Jenkins
// (Manage -> job -> Configure) at the SAME spec: the cron() below only re-arms
// after a build completes, and every config.xml re-post resets the job's
// <triggers/> - without the job-level timer a re-post without a manual build
// silently kills the nightly (knowledge_base/doc/jenkins-pipeline.md).
//
// Data safety: the pipeline only writes data/market.duckdb + logs/. It never
// touches Statements/, ledger.sqlite, or git state. data/ and logs/ are
// bind-mounted with the ABSOLUTE host path from .env (WORKSPACE_DIR_HOST) -
// relative sources get resolved inside the Docker Desktop VM and silently
// orphan there (kb lesson, 2026-08-14).
//
// The DuckDB preflight refuses to run when data/market.duckdb is missing, and
// waits while another process (a running Trade History API server attaches it
// read-only) holds the file lock, because DuckDB allows a single attaching
// process at a time.
// =============================================================================

pipeline {
    agent {
        node {
            label 'built-in'
            customWorkspace '/work/chanmainvest/trade_history'
        }
    }

    // 04:30 daily; keep the job-level Build periodically trigger in sync.
    triggers { cron('30 4 * * *') }

    options {
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '30'))
        timeout(time: 3, unit: 'HOURS')
        disableConcurrentBuilds()
    }

    stages {

        // ---------------------------------------------------------------------
        // 0. Build / refresh the market-refresh image from the live worktree.
        //
        // The build only needs base-image metadata from the registry, so a
        // transient DNS failure must not tank the nightly run - retry, and
        // proceed on a cached image. A genuine Dockerfile/dependency error
        // still fails.
        // ---------------------------------------------------------------------
        stage('Build market-refresh image') {
            steps {
                sh '''set +e
# Fail fast if this build landed in an empty suffixed workspace (@2, @3, ...),
# which happens when another build still holds the main customWorkspace.
if [ ! -f docker-compose.yml ]; then
    echo "FATAL: docker-compose.yml not found in $(pwd) - this build got an empty @N workspace while another build holds the real one. Re-run once no other nightly build is active."
    exit 1
fi
for attempt in 1 2 3; do
    echo "--- image build attempt $attempt/3 ---"
    docker compose build market-refresh && exit 0
    echo "build attempt $attempt failed (exit $?), waiting 15s before retry..."
    sleep 15
done
if docker image inspect trade-history-market:latest >/dev/null 2>&1; then
    echo "WARN: image build failed (likely transient registry/DNS), but trade-history-market:latest is cached - proceeding with the cached image."
    exit 0
fi
echo "ERROR: image build failed and no cached image exists. Cannot proceed."
exit 1
'''
            }
        }

        // ---------------------------------------------------------------------
        // 1. Preflight: the real database must exist and be lockable.
        //
        // config.py mkdirs missing data dirs, so a wrong bind path would
        // silently scrape into a fresh empty market.duckdb - refuse instead.
        // The read-write attach fails while any other process (host API
        // server) holds the DuckDB file; retry ~1 min before giving up.
        // ---------------------------------------------------------------------
        stage('Preflight') {
            steps {
                sh '''set -e
if [ ! -f data/market.duckdb ]; then
    echo "FATAL: data/market.duckdb not found under $(pwd) - refusing to scrape into a fresh database in the wrong place."
    exit 1
fi
docker compose run --rm -T market-refresh python - <<'PY'
import sys
import time

import duckdb

DB = "/app/data/market.duckdb"
last = None
for attempt in range(1, 7):
    try:
        con = duckdb.connect(DB)  # read-write attach fails while another process holds the file
        con.close()
        print(f"market.duckdb is writable (attempt {attempt})")
        sys.exit(0)
    except Exception as exc:
        last = exc
        print(f"attempt {attempt}/6: {exc}")
        time.sleep(10)
sys.exit(f"market.duckdb is locked by another process; stop the Trade History API server and re-run: {last}")
PY
'''
            }
        }

        // ---------------------------------------------------------------------
        // 2. Held symbols: prices, profiles, dividends, splits, financials,
        //    earnings, implied-vol snapshots, and FX.
        // 3. Benchmarks (SPY/QQQ/...) are not holdings, so refresh-all skips
        //    them; RRG and chart views need them refreshed too.
        // ---------------------------------------------------------------------
        stage('Refresh market data') {
            steps {
                sh 'docker compose run --rm -T market-refresh ledger market refresh-all'
            }
        }

        stage('Refresh benchmarks') {
            steps {
                sh 'docker compose run --rm -T market-refresh ledger market refresh-benchmarks'
            }
        }
    }

    post {
        success {
            echo 'Nightly market-data refresh completed.'
        }
        failure {
            echo 'Nightly market-data refresh FAILED. Most common cause: another process holds data/market.duckdb (the Trade History API server opens it lazily on viz/performance requests). Stop the API, then re-run this job.'
        }
    }
}
