from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task

from resume_agent_crewai.models import llm


@CrewBase
class ResumeCrew:
    """Propose revisions without access to the file system."""

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def resume_reader_writer(self) -> Agent:
        return Agent(config=self.agents_config["resume_reader_writer"], llm=llm(reader=True))

    @agent
    def resume_reviewer(self) -> Agent:
        return Agent(config=self.agents_config["resume_reviewer"], llm=llm())

    @agent
    def hiring_manager(self) -> Agent:
        return Agent(config=self.agents_config["hiring_manager"], llm=llm())

    @task
    def draft_edits(self) -> Task:
        return Task(config=self.tasks_config["draft_edits"])

    @task
    def review_resume(self) -> Task:
        return Task(config=self.tasks_config["review_resume"])

    @task
    def finalize_resume(self) -> Task:
        return Task(config=self.tasks_config["finalize_resume"])

    @crew
    def crew(self) -> Crew:
        return Crew(agents=self.agents, tasks=self.tasks, process=Process.sequential, tracing=False)
