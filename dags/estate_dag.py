from airflow.decorators import dag, task
import pendulum
from app.pipeline import seed_regions,collect_many,codes,rolling_months
@dag(dag_id="realestatehub_apartment_contracts",schedule="30 3 * * *",start_date=pendulum.datetime(2026,12,23,tz="Asia/Seoul"),catchup=False,max_active_runs=1,max_active_tasks=1,default_args={"retries":1,"retry_delay":pendulum.duration(minutes=10)},tags=["public-data","real-estate"])
def estate():
    @task
    def prepare():
        seed_regions(); return rolling_months()
    @task
    def refresh(month):
        collect_many(month,codes())
    refresh.expand(month=prepare())
estate()
