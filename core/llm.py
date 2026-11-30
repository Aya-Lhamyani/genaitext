"""Appel du modèle de langage (Gemini, via l'API compatible avec la bibliothèque openai)."""
from __future__ import annotations
import os
import random
import time
from dataclasses import dataclass
from openai import APIConnectionError, OpenAI

MODELE_PAR_DEFAUT = "gemini-3.5-flash-lite"
URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai/"
ATTENTE_MAX_S = 20.0  # on n'attend jamais plus de 20 s entre deux essais
CODES_TEMPORAIRES = {500, 502, 503, 504}  # erreurs côté fournisseur, qui passent souvent d'elles-mêmes


class LLMIndisponible(RuntimeError):
    """Le fournisseur du modèle ne répond pas correctement, même après plusieurs tentatives."""


class QuotaError(LLMIndisponible):
    """Limite de requêtes (429) encore atteinte après plusieurs tentatives."""


class ModeleSurcharge(LLMIndisponible):
    """Erreur temporaire du fournisseur (503, délai dépassé...) toujours présente après plusieurs tentatives."""


@dataclass
class LLMResponse:
    text: str          # la réponse du modèle
    latency_s: float   # temps de réponse total (attentes de reprise comprises)
    model: str         # modèle qui a réellement répondu


class LLMClient:
    def complete(self, system: str, messages: list[dict], max_tokens: int = 4096) -> LLMResponse:
        raise NotImplementedError


def est_limite_de_requetes(e: Exception) -> bool:
    if getattr(e, "status_code", None) == 429:
        return True
    texte = str(e).lower()
    return "429" in texte or "rate limit" in texte or "quota" in texte


def est_quota_journalier(e: Exception) -> bool:
    """Quota du jour épuisé : réessayer dans quelques secondes ne sert à rien."""
    texte = str(e).lower().replace(" ", "")
    return "perday" in texte or "daily" in texte


def est_erreur_temporaire(e: Exception) -> bool:
    """Erreur du fournisseur (500, 502, 503, 504) ou problème de connexion / délai dépassé."""
    return getattr(e, "status_code", None) in CODES_TEMPORAIRES or isinstance(e, APIConnectionError)


def _retry_after(e: Exception) -> float:
    reponse = getattr(e, "response", None)
    entetes = getattr(reponse, "headers", None) or {}
    try:
        return float(entetes.get("retry-after", 0))
    except (TypeError, ValueError):
        return 0.0


class OpenAICompatibleClient(LLMClient):
    def __init__(self, model: str, base_url: str, api_key: str, modele_secours: str | None = None,
                 max_essais: int = 4, delai_initial: float = 2.0):
        self.model = model
        self.modele_secours = modele_secours or None
        self.max_essais = max_essais
        self.delai_initial = delai_initial
        # timeout : on abandonne après 30 s ; max_retries=0 : la reprise est gérée ici, pas en double par la bibliothèque
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=30, max_retries=0)

    def _appeler(self, modele: str, system: str, messages: list[dict], max_tokens: int):
        """Appelle le modèle ; en cas de 429 ou d'erreur temporaire, attend puis réessaie avec un délai qui double."""
        delai = self.delai_initial
        for essai in range(1, self.max_essais + 1):
            try:
                return self.client.chat.completions.create(
                    model=modele,
                    max_tokens=max_tokens,
                    temperature=0,  # réponses stables, important pour du SQL
                    messages=[{"role": "system", "content": system}, *messages],
                )
            except Exception as e:
                quota = est_limite_de_requetes(e)
                if not (quota or est_erreur_temporaire(e)):
                    raise  # erreur qui ne passera pas en réessayant (requête invalide, clé refusée...)
                if (quota and est_quota_journalier(e)) or essai == self.max_essais:
                    if quota:
                        raise QuotaError(f"Limite de requêtes atteinte pour le modèle {modele}.") from e
                    raise ModeleSurcharge(
                        f"Le modèle {modele} est temporairement surchargé (erreur du fournisseur) : réessayez dans quelques instants."
                    ) from e
                attente = min(max(delai, _retry_after(e)), ATTENTE_MAX_S) + random.uniform(0, 1)
                nature = "Limite atteinte (429)" if quota else "Erreur temporaire du fournisseur"
                print(f"[LLM] {nature} sur {modele}. Nouvel essai dans {attente:.1f}s ({essai}/{self.max_essais})")
                time.sleep(attente)
                delai *= 2

    def complete(self, system, messages, max_tokens=4096):
        t0 = time.perf_counter()
        modeles = [self.model] + ([self.modele_secours] if self.modele_secours else [])
        derniere_erreur = None
        for modele in modeles:
            try:
                r = self._appeler(modele, system, messages, max_tokens)
                return LLMResponse(r.choices[0].message.content or "", time.perf_counter() - t0, modele)
            except LLMIndisponible as e:  # on passe au modèle de secours, s'il y en a un
                derniere_erreur = e
        raise derniere_erreur


def get_client() -> LLMClient:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("La variable GEMINI_API_KEY est absente : définissez-la dans le terminal du backend.")
    return OpenAICompatibleClient(
        model=os.environ.get("LLM_MODEL", MODELE_PAR_DEFAUT),
        base_url=URL_GEMINI,
        api_key=key,
        modele_secours=os.environ.get("LLM_MODEL_SECOURS"),  # facultatif : modèle utilisé si le premier est saturé
    )