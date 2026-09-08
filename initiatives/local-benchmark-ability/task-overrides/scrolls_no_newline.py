"""SCROLLS task variants with a chat-safe stop sequence."""

from lm_eval.api.instance import Instance
from lm_eval.tasks.scrolls.task import GovReport as _GovReport


class GovReport(_GovReport):
    """GovReport without the upstream hardcoded newline stop."""

    def construct_requests(
        self, doc, ctx, chat_template=None, apply_chat_template=False, **kwargs
    ):
        return Instance(
            request_type="generate_until",
            doc=doc,
            arguments=(ctx, {"until": ["</s>"]}),
            idx=0,
            **kwargs,
        )
