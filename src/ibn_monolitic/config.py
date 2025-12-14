import logging
from dotenv import load_dotenv
from kubernetes import client, config

# Load Environment Variables
load_dotenv()

# Section 3.1.1: System Logging (Observation)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [THESIS-LOG] - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def get_k8s_client() -> client.ApiClient | None:
    """
    Tries to load Kubernetes config. Returns None if unable (Dry Run Mode).
    """
    try:
        # Tries local ~/.kube/config or In-Cluster config
        config.load_kube_config()
        logger.info("Kubernetes Configuration Loaded Successfully.")
        return client.ApiClient()
    except Exception as e:
        logger.warning(
            f"Failed to load K8s config: {e}. System running in SIMULATION mode."
        )
        return None


# Singleton instance to be shared across modules
k8s_api_client = get_k8s_client()
