import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { HealthBadge } from '../components/HealthBadge'
import { DatasetsPanel } from '../components/DatasetsPanel'
import { DocumentsPanel } from '../components/DocumentsPanel'
import { ExperimentComparison } from '../components/ExperimentComparison'
import { ExperimentsPanel } from '../components/ExperimentsPanel'
import { QueryPanel } from '../components/QueryPanel'
import { TraceInspector } from '../components/TraceInspector'
import { useAuth } from '../auth/context'
import {
  ApiError,
  createProject,
  createWorkspace,
  deleteProject,
  getDashboardStats,
  listProjects,
  listWorkspaces,
} from '../services/api'
import type { Workspace } from '../types/api'

const EMPTY_WORKSPACES: Workspace[] = []

const inputClass =
  'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition-colors placeholder:text-slate-600 focus:border-indigo-500'

function errorMessage(error: unknown): string | null {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error) {
    return 'Something went wrong. Please try again.'
  }
  return null
}

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

export function Dashboard() {
  const { token, user, isDemo } = useAuth()
  const queryClient = useQueryClient()
  const authToken = token ?? ''

  const [chosenWorkspaceId, setChosenWorkspaceId] = useState<string | null>(null)
  const [chosenProjectId, setChosenProjectId] = useState<string | null>(null)
  const [workspaceName, setWorkspaceName] = useState('')
  const [projectName, setProjectName] = useState('')
  const [projectDescription, setProjectDescription] = useState('')

  const workspacesQuery = useQuery({
    queryKey: ['workspaces', token],
    queryFn: () => listWorkspaces(authToken),
    enabled: token !== null,
  })

  const workspaces = workspacesQuery.data ?? EMPTY_WORKSPACES

  const selectedWorkspaceId =
    chosenWorkspaceId !== null &&
    workspaces.some((workspace) => workspace.id === chosenWorkspaceId)
      ? chosenWorkspaceId
      : (workspaces[0]?.id ?? null)

  const statsQuery = useQuery({
    queryKey: ['dashboard-stats', token],
    queryFn: () => getDashboardStats(authToken),
    enabled: token !== null,
    refetchInterval: 5000,
  })
  const dashboardStats = statsQuery.data

  const projectsQuery = useQuery({
    queryKey: ['projects', token, selectedWorkspaceId],
    queryFn: () => listProjects(authToken, selectedWorkspaceId ?? undefined),
    enabled: token !== null && selectedWorkspaceId !== null,
  })

  const projects = projectsQuery.data ?? []

  // Auto-open the seeded project for demo visitors; an explicit empty string means the
  // visitor closed it and should not be re-opened automatically.
  const demoDefaultProjectId =
    isDemo && chosenProjectId === null ? (projectsQuery.data?.[0]?.id ?? null) : null
  const activeProjectId = chosenProjectId ?? demoDefaultProjectId

  const createWorkspaceMutation = useMutation({
    mutationFn: (name: string) => createWorkspace(authToken, name),
    onSuccess: (workspace) => {
      setWorkspaceName('')
      setChosenWorkspaceId(workspace.id)
      void queryClient.invalidateQueries({ queryKey: ['workspaces'] })
    },
  })

  const createProjectMutation = useMutation({
    mutationFn: (payload: { name: string; description?: string }) =>
      createProject(authToken, {
        workspace_id: selectedWorkspaceId ?? '',
        ...payload,
      }),
    onSuccess: () => {
      setProjectName('')
      setProjectDescription('')
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })

  const deleteProjectMutation = useMutation({
    mutationFn: (projectId: string) => deleteProject(authToken, projectId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
    },
  })

  function handleCreateWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = workspaceName.trim()
    if (name.length > 0) {
      createWorkspaceMutation.mutate(name)
    }
  }

  function handleCreateProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = projectName.trim()
    if (name.length > 0 && selectedWorkspaceId !== null) {
      createProjectMutation.mutate({
        name,
        description: projectDescription.trim() || undefined,
      })
    }
  }

  const selectedWorkspace =
    workspaces.find((workspace) => workspace.id === selectedWorkspaceId) ?? null

  const selectedProject =
    projects.find((project) => project.id === activeProjectId) ?? null

  const stats = [
    { label: 'Workspaces', value: dashboardStats?.workspace_count ?? '—' },
    { label: 'Projects', value: dashboardStats?.project_count ?? '—' },
    {
      label: 'Documents indexed',
      value: dashboardStats
        ? `${dashboardStats.indexed_document_count}/${dashboardStats.document_count}`
        : '—',
    },
    {
      label: 'Experiments',
      value: dashboardStats
        ? `${dashboardStats.experiment_count} total · ${dashboardStats.succeeded_experiment_count} passed`
        : '—',
    },
  ]

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Dashboard</h1>
          <p className="mt-1 text-sm text-slate-400">
            {user
              ? isDemo
                ? 'Sample data · read-only public demo'
                : `Signed in as ${user.email}`
              : 'Workspaces and projects'}
          </p>
        </div>
        <HealthBadge />
      </div>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map((stat) => (
          <div
            key={stat.label}
            className="rounded-xl border border-slate-800 bg-slate-900/40 p-5"
          >
            <p className="text-xs uppercase tracking-wide text-slate-500">{stat.label}</p>
            <p className="mt-2 text-2xl font-semibold text-white">{stat.value}</p>
          </div>
        ))}
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
          <h2 className="text-base font-semibold text-white">Workspaces</h2>
          <p className="mt-1 text-sm text-slate-400">
            Workspaces group the projects you evaluate.
          </p>

          <form className="mt-4 flex gap-2" onSubmit={handleCreateWorkspace}>
            <input
              className={inputClass}
              type="text"
              placeholder="New workspace name"
              maxLength={120}
              value={workspaceName}
              onChange={(event) => setWorkspaceName(event.target.value)}
              disabled={isDemo}
            />
            <button
              type="submit"
              disabled={
                isDemo ||
                createWorkspaceMutation.isPending ||
                workspaceName.trim().length === 0
              }
              className="shrink-0 rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Add
            </button>
          </form>
          {isDemo ? (
            <p className="mt-2 text-xs text-amber-300/80">
              Workspace creation is disabled in the demo.
            </p>
          ) : null}

          {errorMessage(createWorkspaceMutation.error) ? (
            <p className="mt-3 text-sm text-rose-300">
              {errorMessage(createWorkspaceMutation.error)}
            </p>
          ) : null}

          <div className="mt-4 space-y-2">
            {workspacesQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading workspaces…</p>
            ) : null}

            {!workspacesQuery.isLoading && workspaces.length === 0 ? (
              <p className="rounded-lg border border-dashed border-slate-700 px-4 py-6 text-center text-sm text-slate-500">
                No workspaces yet. Create one to get started.
              </p>
            ) : null}

            {workspaces.map((workspace) => {
              const active = workspace.id === selectedWorkspaceId
              return (
                <button
                  key={workspace.id}
                  type="button"
                  onClick={() => setChosenWorkspaceId(workspace.id)}
                  className={[
                    'block w-full rounded-lg border px-4 py-3 text-left transition-colors',
                    active
                      ? 'border-indigo-500/60 bg-indigo-500/10'
                      : 'border-slate-800 bg-slate-950/40 hover:border-slate-600',
                  ].join(' ')}
                >
                  <span className="block text-sm font-medium text-white">{workspace.name}</span>
                  <span className="mt-1 block text-xs text-slate-500">
                    Created {formatDate(workspace.created_at)}
                  </span>
                </button>
              )
            })}
          </div>
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">Projects</h2>
              <p className="mt-1 text-sm text-slate-400">
                {selectedWorkspace
                  ? `Projects in ${selectedWorkspace.name}`
                  : 'Select or create a workspace first'}
              </p>
            </div>
          </div>

          {selectedWorkspaceId !== null ? (
            <form className="mt-4 space-y-2" onSubmit={handleCreateProject}>
              <input
                className={inputClass}
                type="text"
                placeholder="New project name"
                maxLength={120}
                value={projectName}
                onChange={(event) => setProjectName(event.target.value)}
                disabled={isDemo}
              />
              <div className="flex gap-2">
                <input
                  className={inputClass}
                  type="text"
                  placeholder="Description (optional)"
                  value={projectDescription}
                  onChange={(event) => setProjectDescription(event.target.value)}
                  disabled={isDemo}
                />
                <button
                  type="submit"
                  disabled={
                    isDemo ||
                    createProjectMutation.isPending ||
                    projectName.trim().length === 0
                  }
                  className="shrink-0 rounded-lg bg-indigo-500 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Add
                </button>
              </div>
              {isDemo ? (
                <p className="text-xs text-amber-300/80">
                  Project creation is disabled in the demo.
                </p>
              ) : null}
            </form>
          ) : null}

          {errorMessage(createProjectMutation.error) ? (
            <p className="mt-3 text-sm text-rose-300">
              {errorMessage(createProjectMutation.error)}
            </p>
          ) : null}

          {errorMessage(deleteProjectMutation.error) ? (
            <p className="mt-3 text-sm text-rose-300">
              {errorMessage(deleteProjectMutation.error)}
            </p>
          ) : null}

          <div className="mt-4 space-y-3">
            {projectsQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading projects…</p>
            ) : null}

            {selectedWorkspaceId !== null &&
            !projectsQuery.isLoading &&
            projects.length === 0 ? (
              <p className="rounded-lg border border-dashed border-slate-700 px-4 py-8 text-center text-sm text-slate-500">
                No projects in this workspace yet.
              </p>
            ) : null}

            {projects.map((project) => (
              <article
                key={project.id}
                className={[
                  'flex items-start justify-between gap-4 rounded-lg border p-4',
                  project.id === activeProjectId
                    ? 'border-indigo-500/60 bg-indigo-500/10'
                    : 'border-slate-800 bg-slate-950/40',
                ].join(' ')}
              >
                <div>
                  <h3 className="text-sm font-medium text-white">{project.name}</h3>
                  {project.description ? (
                    <p className="mt-1 text-sm text-slate-400">{project.description}</p>
                  ) : null}
                  <p className="mt-2 text-xs text-slate-500">
                    Updated {formatDate(project.updated_at)}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setChosenProjectId(project.id)}
                    className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 transition-colors hover:border-indigo-500/60 hover:text-indigo-300"
                  >
                    Documents
                  </button>
                  {!isDemo ? (
                    <button
                      type="button"
                      onClick={() => deleteProjectMutation.mutate(project.id)}
                      disabled={deleteProjectMutation.isPending}
                      className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 transition-colors hover:border-rose-500/60 hover:text-rose-300 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      Delete
                    </button>
                  ) : null}
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>

      {selectedProject ? (
        <div className="space-y-6">
          <QueryPanel
            key={selectedProject.id}
            token={authToken}
            project={selectedProject}
            readOnly={isDemo}
          />
          <DocumentsPanel
            token={authToken}
            project={selectedProject}
            onClose={() => setChosenProjectId('')}
            readOnly={isDemo}
          />
          <DatasetsPanel token={authToken} project={selectedProject} readOnly={isDemo} />
          <ExperimentsPanel token={authToken} project={selectedProject} readOnly={isDemo} />
          <ExperimentComparison
            token={authToken}
            project={selectedProject}
          />
          <TraceInspector token={authToken} project={selectedProject} />
        </div>
      ) : null}
    </div>
  )
}
