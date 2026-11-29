"""LangGraph streaming."""

from __future__ import annotations

from typing import Any, Generator

from mediumbloggenerator.graph.builder import app as workflow
from mediumbloggenerator.api.serialization import (
    create_sse_event,
    get_plan_task_map,
    make_serializable,
    normalize_stream_chunk,
)
from mediumbloggenerator.api.settings import logger
from mediumbloggenerator.api.storage import save_final_markdown


class WorkflowStreamer:
    """Runs the workflow for one request and emits SSE messages."""

    def __init__(
        self,
        topic: str,
        run_id: str,
    ) -> None:
        self.topic = topic
        self.run_id = run_id

        self.config = {
            "configurable": {
                "thread_id": run_id,
            }
        }

        self.workflow_input = {
            "topic": topic,
            "sections": [],
        }

        self.task_map: dict[int, dict[str, Any]] = {}
        self.completed_task_ids: set[int] = set()

        self.final_markdown = ""
        self.workers_completed_event_sent = False
        self.reducer_started_event_sent = False

    def run(self) -> Generator[str, None, None]:
        """
        Run the existing LangGraph workflow and stream
        observable execution updates to the browser.

        This exposes:
        - node status
        - routing decision
        - research queries and source count
        - structured article plan
        - completed sections
        - image-processing status
        - final Markdown

        It does not expose private model reasoning.
        """

        yield create_sse_event(
            {
                "type": "run_started",
                "run_id": self.run_id,
                "topic": self.topic,
            }
        )

        yield create_sse_event(
            {
                "type": "stage",
                "id": "router",
                "label": "Analyze the request",
                "status": "running",
                "detail": (
                    "Determining whether the topic requires "
                    "current web research."
                ),
            }
        )

        try:
            stream = workflow.stream(
                self.workflow_input,
                config=self.config,
                stream_mode="updates",
                subgraphs=True,
            )

            for raw_chunk in stream:
                namespace, updates = normalize_stream_chunk(
                    raw_chunk
                )

                if not updates:
                    continue

                for node_name, raw_node_update in updates.items():
                    node_update = make_serializable(
                        raw_node_update
                    )

                    if not isinstance(node_update, dict):
                        node_update = {}

                    if node_name == "router":
                        yield from self._on_router(node_update)

                    elif node_name == "research":
                        yield from self._on_research(node_update)

                    elif node_name == "orchestrator":
                        yield from self._on_orchestrator(node_update)

                    elif node_name == "worker":
                        yield from self._on_worker(node_update)

                    # Reducer subgraph: merge
                    elif node_name == "merge_content":
                        yield from self._on_merge_content(namespace)

                    # Reducer subgraph: image plan
                    elif node_name == "decide_images":
                        yield from self._on_decide_images(node_update, namespace)

                    # Reducer subgraph: image generation and final text
                    elif node_name == "generate_and_place_images":
                        yield from self._on_generate_images(node_update, namespace)

                    # Root reducer update
                    elif node_name == "reducer":
                        self._on_reducer(node_update)

            yield from self._finish()

        except GeneratorExit:
            logger.info(
                "Browser disconnected from run %s",
                self.run_id,
            )
            raise

        except Exception as error:
            logger.exception(
                "Workflow run %s failed",
                self.run_id,
            )

            yield create_sse_event(
                {
                    "type": "error",
                    "run_id": self.run_id,
                    "message": str(error),
                }
            )

    def _on_router(
        self,
        node_update: dict[str, Any],
    ) -> Generator[str, None, None]:
        mode = str(
            node_update.get(
                "mode",
                "closed_book",
            )
        )

        needs_research = bool(
            node_update.get(
                "needs_research",
                False,
            )
        )

        queries = node_update.get(
            "queries",
            [],
        )

        yield create_sse_event(
            {
                "type": "routing",
                "mode": mode,
                "needs_research": needs_research,
                "queries": queries,
            }
        )

        yield create_sse_event(
            {
                "type": "stage",
                "id": "router",
                "label": "Analyze the request",
                "status": "completed",
                "detail": (
                    f"Selected {mode.replace('_', ' ')} mode."
                ),
            }
        )

        if needs_research:
            yield create_sse_event(
                {
                    "type": "stage",
                    "id": "research",
                    "label": "Research authoritative sources",
                    "status": "running",
                    "detail": (
                        "Searching the web and preparing "
                        "a deduplicated evidence pack."
                    ),
                }
            )

        else:
            yield create_sse_event(
                {
                    "type": "stage",
                    "id": "orchestrator",
                    "label": "Create the article plan",
                    "status": "running",
                    "detail": (
                        "Creating the article structure, "
                        "goals and writing tasks."
                    ),
                }
            )

    def _on_research(
        self,
        node_update: dict[str, Any],
    ) -> Generator[str, None, None]:
        evidence = node_update.get(
            "evidence",
            [],
        )

        if not isinstance(evidence, list):
            evidence = []

        yield create_sse_event(
            {
                "type": "research_complete",
                "count": len(evidence),
                "evidence": evidence[:12],
            }
        )

        yield create_sse_event(
            {
                "type": "stage",
                "id": "research",
                "label": "Research authoritative sources",
                "status": "completed",
                "detail": (
                    f"Prepared {len(evidence)} "
                    "deduplicated sources."
                ),
            }
        )

        yield create_sse_event(
            {
                "type": "stage",
                "id": "orchestrator",
                "label": "Create the article plan",
                "status": "running",
                "detail": (
                    "Creating sections, goals, bullets "
                    "and target word counts."
                ),
            }
        )

    def _on_orchestrator(
        self,
        node_update: dict[str, Any],
    ) -> Generator[str, None, None]:
        plan = node_update.get(
            "plan",
            {},
        )

        if not isinstance(plan, dict):
            plan = {}

        self.task_map = get_plan_task_map(plan)

        yield create_sse_event(
            {
                "type": "plan",
                "plan": plan,
            }
        )

        yield create_sse_event(
            {
                "type": "stage",
                "id": "orchestrator",
                "label": "Create the article plan",
                "status": "completed",
                "detail": (
                    f"Created {len(self.task_map)} "
                    "article sections."
                ),
            }
        )

        yield create_sse_event(
            {
                "type": "stage",
                "id": "workers",
                "label": "Write the planned sections",
                "status": "running",
                "detail": (
                    "Section workers are writing "
                    "the article in parallel."
                ),
            }
        )

    def _on_worker(
        self,
        node_update: dict[str, Any],
    ) -> Generator[str, None, None]:
        sections = node_update.get(
            "sections",
            [],
        )

        if not isinstance(sections, list):
            sections = []

        for section in sections:
            if not isinstance(
                section,
                (list, tuple),
            ):
                continue

            if len(section) != 2:
                continue

            raw_task_id, section_markdown = section

            try:
                task_id = int(raw_task_id)
            except (TypeError, ValueError):
                continue

            # A parallel worker update should be sent once.
            if task_id in self.completed_task_ids:
                continue

            self.completed_task_ids.add(task_id)

            task_information = self.task_map.get(
                task_id,
                {},
            )

            title = task_information.get(
                "title",
                f"Section {task_id}",
            )

            yield create_sse_event(
                {
                    "type": "section_complete",
                    "task_id": task_id,
                    "title": title,
                    "markdown": str(section_markdown),
                    "completed": len(
                        self.completed_task_ids
                    ),
                    "total": len(self.task_map),
                }
            )

        if (
            self.task_map
            and len(self.completed_task_ids) >= len(self.task_map)
            and not self.workers_completed_event_sent
        ):
            self.workers_completed_event_sent = True

            yield create_sse_event(
                {
                    "type": "stage",
                    "id": "workers",
                    "label": "Write the planned sections",
                    "status": "completed",
                    "detail": (
                        f"Completed all "
                        f"{len(self.task_map)} sections."
                    ),
                }
            )

            yield create_sse_event(
                {
                    "type": "stage",
                    "id": "reducer",
                    "label": "Assemble the final article",
                    "status": "running",
                    "detail": (
                        "Merging the sections and "
                        "planning useful visuals."
                    ),
                }
            )

            self.reducer_started_event_sent = True

    def _on_merge_content(
        self,
        namespace: tuple[str, ...],
    ) -> Generator[str, None, None]:
        if not self.reducer_started_event_sent:
            yield create_sse_event(
                {
                    "type": "stage",
                    "id": "reducer",
                    "label": "Assemble the final article",
                    "status": "running",
                    "detail": (
                        "Merging the sections and "
                        "planning useful visuals."
                    ),
                }
            )

            self.reducer_started_event_sent = True

        yield create_sse_event(
            {
                "type": "substage",
                "id": "merge_content",
                "label": "Merged all written sections",
                "status": "completed",
                "namespace": list(namespace),
            }
        )

    def _on_decide_images(
        self,
        node_update: dict[str, Any],
        namespace: tuple[str, ...],
    ) -> Generator[str, None, None]:
        image_specs = node_update.get(
            "image_specs",
            [],
        )

        if not isinstance(image_specs, list):
            image_specs = []

        yield create_sse_event(
            {
                "type": "images_planned",
                "count": len(image_specs),
                "images": image_specs,
            }
        )

        yield create_sse_event(
            {
                "type": "substage",
                "id": "decide_images",
                "label": (
                    f"Planned {len(image_specs)} "
                    "technical visual"
                    f"{'' if len(image_specs) == 1 else 's'}"
                ),
                "status": "completed",
                "namespace": list(namespace),
            }
        )

    def _on_generate_images(
        self,
        node_update: dict[str, Any],
        namespace: tuple[str, ...],
    ) -> Generator[str, None, None]:
        generated_final = node_update.get(
            "final"
        )

        if generated_final:
            self.final_markdown = str(
                generated_final
            )

        yield create_sse_event(
            {
                "type": "substage",
                "id": "generate_images",
                "label": "Generated and placed visuals",
                "status": "completed",
                "namespace": list(namespace),
            }
        )

    def _on_reducer(
        self,
        node_update: dict[str, Any],
    ) -> None:
        generated_final = node_update.get(
            "final"
        )

        if generated_final:
            self.final_markdown = str(
                generated_final
            )

    def _finish(self) -> Generator[str, None, None]:
        # -----------------------------------------------------
        # Retrieve the final checkpoint when the root reducer
        # update did not contain the complete final output.
        # -----------------------------------------------------
        if not self.final_markdown:
            snapshot = workflow.get_state(self.config)

            state_values = getattr(
                snapshot,
                "values",
                {},
            )

            if isinstance(state_values, dict):
                self.final_markdown = str(
                    state_values.get(
                        "final",
                        "",
                    )
                )

        if not self.final_markdown:
            raise RuntimeError(
                "The workflow completed but did not return final Markdown."
            )

        save_final_markdown(
            run_id=self.run_id,
            markdown=self.final_markdown,
        )

        yield create_sse_event(
            {
                "type": "stage",
                "id": "reducer",
                "label": "Assemble the final article",
                "status": "completed",
                "detail": "The final Markdown article is ready.",
            }
        )

        yield create_sse_event(
            {
                "type": "final",
                "run_id": self.run_id,
                "markdown": self.final_markdown,
                "download_url": (
                    f"/api/runs/{self.run_id}/download"
                ),
            }
        )

        yield create_sse_event(
            {
                "type": "done",
                "run_id": self.run_id,
            }
        )


def stream_workflow(
    topic: str,
    run_id: str,
) -> Generator[str, None, None]:
    """Stream one workflow run as Server-Sent Events."""

    yield from WorkflowStreamer(topic, run_id).run()
