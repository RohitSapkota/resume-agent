from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task

from resume_agent_crewai.models import llm


@CrewBase
class WebsiteCrew:
    """Curate highlights from verified lines. Rendering happens locally."""

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def content_strategist(self) -> Agent:
        return Agent(config=self.agents_config["content_strategist"], llm=llm(reader=True))

    @agent
    def website_engineer(self) -> Agent:
        return Agent(config=self.agents_config["website_engineer"], llm=llm())

    @task
    def craft_content_outline(self) -> Task:
        return Task(config=self.tasks_config["craft_content_outline"])

    @task
    def select_highlights(self) -> Task:
        return Task(config=self.tasks_config["select_highlights"])

    @crew
    def crew(self) -> Crew:
        return Crew(agents=self.agents, tasks=self.tasks, process=Process.sequential, tracing=False)
