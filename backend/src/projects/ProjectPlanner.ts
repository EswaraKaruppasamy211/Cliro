import type { ProjectTemplate } from './ProjectWorkspace';

export interface ProjectBlueprintFile {
    path: string;
    content: string;
}

export interface ProjectBlueprint {
    projectName: string;
    description: string;
    template: ProjectTemplate;
    language: string;
    frontend: string;
    backend: string;
    database: string;
    features: string[];
    roles: string[];
    folders: string[];
    files: ProjectBlueprintFile[];
    dependencies: string[];
    commands: string[];
    testPlan: string[];
    openInVSCode: boolean;
}

export interface ProjectBuildIdea {
    name: string;
    template: ProjectTemplate;
    openInVSCode: boolean;
    blueprint: ProjectBlueprint;
}

const featureSets: Array<{ pattern: RegExp; roles: string[]; features: string[] }> = [
    {
        pattern: /\b(?:attendance|classroom|school|college)\b/i,
        roles: ['Admin', 'Faculty', 'Student'],
        features: ['Class and course management', 'Attendance recording', 'Attendance history', 'Summary dashboard']
    },
    {
        pattern: /\b(?:placement|recruit|job portal)\b/i,
        roles: ['Admin', 'Student', 'Faculty', 'Company'],
        features: ['Authentication', 'Student profiles', 'Skill profiles', 'Job listings', 'Applications', 'Placement tracking', 'Company management', 'Analytics', 'Notifications']
    },
    {
        pattern: /\b(?:daily\s+tasks?|task\s+manager|task\s+management|task\s+tracker|task\s+list|todo|to-do)\b/i,
        roles: ['User'],
        features: ['Add tasks', 'Set due dates and priorities', 'Mark tasks complete', 'Filter today, pending, and completed tasks', 'Remove tasks', 'Save tasks in browser storage', 'View progress and remaining task count']
    },
    {
        pattern: /\b(?:resume|cv)\b/i,
        roles: ['User'],
        features: ['Resume input', 'Structured resume summary', 'Skills overview', 'Review checklist']
    },
    {
        pattern: /\b(?:expense|budget|finance)\b/i,
        roles: ['User'],
        features: ['Record transactions', 'Categorize expenses', 'View spending totals', 'Review recent activity']
    }
];

function safeSuggestedName(idea: string): string {
    const words = idea.match(/[\p{L}\p{N}]+/gu) ?? [];
    const name = words.slice(0, 4)
        .map(word => `${word.charAt(0).toLocaleUpperCase()}${word.slice(1)}`)
        .join('');
    return /^[\p{L}\p{N}][\p{L}\p{N} ._-]{0,79}$/u.test(name) ? name : 'NewProject';
}

function parseIdeaPrompt(prompt: string): { idea: string; name?: string; openInVSCode: boolean } | null {
    let command = prompt.trim().replace(/[?.!]+$/, '').trim();
    const openInVSCode = /\band\s+open(?:\s+it)?(?:\s+in\s+(?:vs\s*code|visual\s+studio\s+code))?$/i.test(command);
    if (openInVSCode) command = command.replace(/\s+and\s+open(?:\s+it)?(?:\s+in\s+(?:vs\s*code|visual\s+studio\s+code))?$/i, '').trim();

    const name = command.match(/\s+called\s+["“]?([\p{L}\p{N}][\p{L}\p{N} ._-]{0,79})["”]?$/iu)?.[1]?.trim();
    if (name) command = command.replace(/\s+called\s+["“]?[\p{L}\p{N}][\p{L}\p{N} ._-]{0,79}["”]?$/iu, '').trim();

    const prefix = command.match(/^(?:please\s+)?(?:build|make|create|develop)(?:\s+me)?\s+(.+)$/iu)
        ?? command.match(/^i\s+want\s+(?:(?:to\s+)?(?:build|make|create|develop)\s+)?(.+)$/iu);
    if (!prefix) return null;
    const idea = prefix[1]
        .replace(/^(?:(?:a|an|the)\s+)?(?:simple|basic|small|full[- ]stack)\s+/i, '')
        .replace(/^(?:a|an|the)\s+/i, '')
        .trim();
    if (!/\b(?:app(?:lication)?|system|website|web\s+app|portal|tool|platform|tracker|manager|management|analyzer|automation|dashboard|landing\s+page|site|to-do|todo)\b/i.test(idea)) {
        return null;
    }
    return idea.length >= 3 ? { idea, name, openInVSCode } : null;
}

export function planProjectIdea(prompt: string): ProjectBuildIdea | null {
    const request = parseIdeaPrompt(prompt);
    if (!request) return null;
    const { idea, openInVSCode } = request;
    const name = request.name || safeSuggestedName(idea);
    const displayIdea = idea.replace(/[^\p{L}\p{N}\s.,'&()-]/gu, '').replace(/\s+/g, ' ').trim() || 'New application';
    const lower = idea.toLocaleLowerCase();
    const template: ProjectTemplate =
        /\b(?:python|automation tool|automation script)\b/i.test(lower) ? 'python'
            : /\b(?:api|server|backend)\b/i.test(lower) ? 'node'
                : /\b(?:static|landing page|html|css)\b/i.test(lower) && !/\b(?:portfolio|website|web app)\b/i.test(lower) ? 'html'
                    : 'react';
    const matchingFeatures = featureSets.find(item => item.pattern.test(idea));
    const roles = matchingFeatures?.roles ?? ['User', 'Admin'];
    const features = matchingFeatures?.features ?? ['Core workflow for the requested idea', 'Review current status', 'Manage records'];
    const language = template === 'python' ? 'Python'
        : template === 'html' ? 'HTML, CSS, JavaScript'
            : template === 'node' ? 'JavaScript'
                : 'TypeScript';
    const description = `A ${displayIdea}.`;
    const dependencies = template === 'react' ? ['react', 'react-dom', 'vite', 'typescript'] : [];
    const commands = template === 'react'
        ? ['npm install (requires separate approval)', 'npm run build (after dependencies are installed)', 'npm run dev (after a verified build)']
        : template === 'node' ? ['node --check index.js', 'npm start (requires separate approval to run)']
            : template === 'python' ? ['python -m py_compile main.py', 'python main.py (requires separate approval to run)']
                : ['Open index.html in a browser'];
    const testPlan = template === 'react'
        ? ['Verify generated files match the approved plan', 'Install declared dependencies only after approval', 'Run the TypeScript/Vite production build']
        : ['Verify generated files match the approved plan', 'Run static syntax checks where available'];

    const genericAppContent = template === 'react'
        ? `const features = ${JSON.stringify(features, null, 2)};\n\nexport default function App() {\n  return (\n    <main>\n      <p className=\"eyebrow\">${name}</p>\n              <h1>${displayIdea}</h1>\n      <p>${description}</p>\n      <section aria-label=\"Planned features\">\n        <h2>Project features</h2>\n        <ul>{features.map((feature) => <li key={feature}>{feature}</li>)}</ul>\n      </section>\n      <section aria-label=\"User roles\">\n        <h2>Roles</h2>\n        <p>${roles.join(' · ')}</p>\n      </section>\n    </main>\n  );\n}\n`
        : '';
    const isTodoApp = /\b(?:daily\s+tasks?|task\s+manager|task\s+management|task\s+tracker|task\s+list|todo|to-do)\b/i.test(idea);
    const appContent = isTodoApp
        ? `import { useState, type FormEvent } from 'react';

type Priority = 'low' | 'normal' | 'high';
type Task = { id: string; title: string; dueDate: string; priority: Priority; completed: boolean };
type TaskFilter = 'all' | 'today' | 'pending' | 'completed';
const STORAGE_KEY = 'cliro-daily-task-manager-v1';

function todayString(): string {
  const date = new Date();
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-');
}

function isTask(value: unknown): value is Task {
  if (!value || typeof value !== 'object') return false;
  const task = value as Partial<Task>;
  return typeof task.id === 'string' && typeof task.title === 'string' &&
    typeof task.dueDate === 'string' && typeof task.completed === 'boolean' &&
    (task.priority === 'low' || task.priority === 'normal' || task.priority === 'high');
}

function readTasks(): { tasks: Task[]; warning: string } {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (!saved) return { tasks: [], warning: '' };
    const parsed: unknown = JSON.parse(saved);
    if (!Array.isArray(parsed)) return { tasks: [], warning: 'Saved task data was invalid and could not be loaded.' };
    return { tasks: parsed.filter(isTask), warning: '' };
  } catch {
    return { tasks: [], warning: 'Browser storage is unavailable. Tasks will remain only for this visit.' };
  }
}

export default function App() {
  const [initial] = useState(readTasks);
  const [tasks, setTasks] = useState<Task[]>(initial.tasks);
  const [storageWarning, setStorageWarning] = useState(initial.warning);
  const [title, setTitle] = useState('');
  const [dueDate, setDueDate] = useState(todayString());
  const [priority, setPriority] = useState<Priority>('normal');
  const [filter, setFilter] = useState<TaskFilter>('all');
  const [formMessage, setFormMessage] = useState('');
  const today = todayString();
  const completedCount = tasks.filter(task => task.completed).length;
  const pendingCount = tasks.length - completedCount;
  const progress = tasks.length ? Math.round(completedCount / tasks.length * 100) : 0;
  const visibleTasks = tasks
    .filter(task => filter === 'today' ? task.dueDate === today
      : filter === 'pending' ? !task.completed
        : filter === 'completed' ? task.completed : true)
    .sort((first, second) => Number(first.completed) - Number(second.completed) || first.dueDate.localeCompare(second.dueDate));

  function saveTasks(nextTasks: Task[]) {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(nextTasks));
      setStorageWarning('');
    } catch {
      setStorageWarning('Browser storage is unavailable. Tasks will remain only for this visit.');
    }
  }

  function addTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = title.trim();
    if (!trimmed) {
      setFormMessage('Enter a task before adding it.');
      return;
    }
    const nextTasks = [...tasks, {
      id: Date.now() + '-' + Math.random().toString(36).slice(2, 8),
      title: trimmed,
      dueDate: dueDate || today,
      priority,
      completed: false
    }];
    setTasks(nextTasks);
    saveTasks(nextTasks);
    setTitle('');
    setDueDate(today);
    setPriority('normal');
    setFilter('all');
    setFormMessage('Task added to your day.');
  }

  function toggleTask(id: string) {
    const nextTasks = tasks.map(task => task.id === id ? { ...task, completed: !task.completed } : task);
    setTasks(nextTasks);
    saveTasks(nextTasks);
  }

  function deleteTask(id: string) {
    const nextTasks = tasks.filter(task => task.id !== id);
    setTasks(nextTasks);
    saveTasks(nextTasks);
  }

  function clearCompleted() {
    const nextTasks = tasks.filter(task => !task.completed);
    setTasks(nextTasks);
    saveTasks(nextTasks);
  }

  function formatDate(value: string) {
    if (value === today) return 'Today';
    const parts = value.split('-').map(Number);
    return new Date(parts[0], parts[1] - 1, parts[2]).toLocaleDateString(undefined, {
      weekday: 'short', month: 'short', day: 'numeric'
    });
  }

  return (
    <main className=\"app-shell\">
      <header className=\"app-header\">
        <a className=\"brand\" href=\"#\">daybook<span>.</span></a>
        <span className=\"today-label\">{new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</span>
      </header>
      <section className=\"welcome\">
        <div><p className=\"eyebrow\">YOUR PERSONAL DAILY PLANNER</p><h1>A little progress<br /><span>every day.</span></h1><p className=\"intro\">Add your tasks, choose a due date, and enjoy checking things off.</p></div>
        <aside className=\"progress-card\"><span>YOUR PROGRESS</span><strong>{progress}%</strong><p>{tasks.length === 0 ? 'A fresh start. Add your first task.' : pendingCount === 0 ? 'Everything is done. Nice work!' : pendingCount + ' task' + (pendingCount === 1 ? '' : 's') + ' left to go.'}</p><div className=\"progress-track\"><span style={{ width: progress + '%' }} /></div></aside>
      </section>
      <section className=\"stats\" aria-label=\"Task summary\">
        <article><span>Total tasks</span><strong>{tasks.length}</strong></article>
        <article><span>Still to do</span><strong>{pendingCount}</strong></article>
        <article><span>Completed</span><strong>{completedCount}</strong></article>
      </section>
      <section className=\"panel\">
        <div className=\"section-title\"><div><p className=\"eyebrow\">MAKE IT HAPPEN</p><h2>Add a task</h2></div></div>
        <form className=\"task-form\" onSubmit={addTask}>
          <label className=\"title-field\">What needs to get done?<input value={title} onChange={event => setTitle(event.target.value)} maxLength={100} placeholder=\"e.g. Plan the week\" required /></label>
          <label>Due date<input type=\"date\" value={dueDate} onChange={event => setDueDate(event.target.value)} required /></label>
          <label>Priority<select value={priority} onChange={event => setPriority(event.target.value as Priority)}><option value=\"normal\">Normal</option><option value=\"high\">High</option><option value=\"low\">Low</option></select></label>
          <button className=\"add-button\" type=\"submit\">+ Add task</button>
        </form>
        {formMessage && <p className=\"form-message\" role=\"status\">{formMessage}</p>}
      </section>
      <section className=\"panel task-panel\">
        <div className=\"section-title\"><div><p className=\"eyebrow\">ONE STEP AT A TIME</p><h2>Your tasks</h2></div><button className=\"clear-button\" type=\"button\" onClick={clearCompleted} disabled={completedCount === 0}>Clear completed</button></div>
        <nav className=\"filters\" aria-label=\"Filter tasks\">
          {(['all', 'today', 'pending', 'completed'] as TaskFilter[]).map(option => <button key={option} type=\"button\" className={filter === option ? 'filter active' : 'filter'} aria-pressed={filter === option} onClick={() => setFilter(option)}>{option === 'all' ? 'All (' + tasks.length + ')' : option.charAt(0).toUpperCase() + option.slice(1)}</button>)}
        </nav>
        {visibleTasks.length === 0 ? <p className=\"empty-state\" role=\"status\">{filter === 'completed' ? 'No completed tasks yet.' : filter === 'today' ? 'No tasks are due today.' : filter === 'pending' ? 'You are all caught up.' : 'Your day is a blank page. Add a task above.'}</p> : (
          <ul className=\"task-list\">{visibleTasks.map(task => <li key={task.id} className={task.completed ? 'task completed' : 'task'}>
            <label className=\"task-check\"><input type=\"checkbox\" checked={task.completed} onChange={() => toggleTask(task.id)} /><span>{task.title}</span></label>
            <span className=\"task-meta\">{formatDate(task.dueDate)} · {task.priority} priority</span>
            <button className=\"delete-button\" type=\"button\" aria-label={'Delete ' + task.title} onClick={() => deleteTask(task.id)}>×</button>
          </li>)}</ul>
        )}
        {storageWarning && <p className=\"storage-warning\" role=\"status\">{storageWarning}</p>}
      </section>
      <footer>Tasks are saved in this browser on this device only.</footer>
    </main>
  );
}
`
        : genericAppContent;
    const files: ProjectBlueprintFile[] = template === 'react'
        ? [
            { path: 'src/App.tsx', content: appContent },
            { path: 'src/style.css', content: isTodoApp
                ? `:root { font-family: Inter, system-ui, sans-serif; color: #24302c; background: #f4f6f1; font-synthesis: none; }\n* { box-sizing: border-box; }\nbody { margin: 0; min-width: 320px; }\nbutton, input, select { font: inherit; }\nbutton { cursor: pointer; }\n.app-shell { max-width: 900px; margin: 0 auto; padding: 24px; }\n.app-header, .section-title, .task { display: flex; align-items: center; justify-content: space-between; gap: 16px; }\n.brand { color: #28523f; font-size: 1.2rem; font-weight: 800; text-decoration: none; }\n.brand span { color: #e7a264; }\n.today-label, .intro, .task-meta, footer { color: #77827c; }\n.welcome { display: grid; grid-template-columns: 1fr 250px; align-items: center; gap: 24px; padding: 46px 0 24px; }\n.eyebrow { margin: 0 0 9px; color: #376c57; font-size: .68rem; font-weight: 800; letter-spacing: .14em; }\nh1, h2 { font-family: Georgia, serif; }\nh1 { margin: 0 0 12px; font-size: clamp(2.6rem, 6vw, 4rem); line-height: 1; }\nh1 span { color: #376c57; font-style: italic; font-weight: 400; }\n.intro { line-height: 1.6; }\n.progress-card, .panel, .stats article { border: 1px solid #e3e9e2; border-radius: 14px; background: #fff; }\n.progress-card { display: grid; gap: 9px; padding: 18px; background: #e8f0e9; }\n.progress-card > span { color: #376c57; font-size: .65rem; font-weight: 800; letter-spacing: .12em; }\n.progress-card strong { font: 2rem Georgia, serif; }\n.progress-card p { margin: 0; color: #77827c; font-size: .76rem; }\n.progress-track { height: 7px; overflow: hidden; border-radius: 9px; background: #fff; }\n.progress-track span { display: block; height: 100%; border-radius: inherit; background: #376c57; transition: width .2s; }\n.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 18px; }\n.stats article { display: grid; gap: 7px; padding: 15px; }\n.stats article span { color: #77827c; font-size: .75rem; }\n.stats article strong { font-size: 1.3rem; }\n.panel { margin-bottom: 18px; padding: 20px; }\n.section-title { margin-bottom: 17px; }\n.section-title h2 { margin: 0; font-size: 1.6rem; }\n.task-form { display: grid; grid-template-columns: minmax(150px, 1fr) 150px 120px auto; align-items: end; gap: 10px; }\n.task-form label { display: grid; gap: 7px; color: #77827c; font-size: .72rem; font-weight: 700; }\n.task-form input, .task-form select { width: 100%; min-width: 0; height: 41px; padding: 0 10px; border: 1px solid #dfe6de; border-radius: 8px; background: #fff; color: #24302c; }\n.add-button { height: 41px; padding: 0 14px; border: 0; border-radius: 8px; background: #376c57; color: #fff; font-weight: 700; white-space: nowrap; }\n.form-message, .storage-warning { color: #376c57; font-size: .78rem; }\n.clear-button, .filter { padding: 8px 11px; border: 1px solid #e3e9e2; border-radius: 8px; background: #fff; color: #68746d; font-size: .74rem; }\n.clear-button:disabled { cursor: not-allowed; opacity: .5; }\n.filters { display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 14px; }\n.filter.active, .filter:hover { border-color: #376c57; background: #e8f0e9; color: #28523f; }\n.task-list { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }\n.task { min-height: 55px; padding: 10px; border: 1px solid #e7ebe5; border-radius: 9px; }\n.task-check { display: flex; align-items: center; gap: 10px; min-width: 0; font-size: .84rem; font-weight: 600; }\n.task-check input { accent-color: #376c57; }\n.task.completed .task-check span { color: #939b96; text-decoration: line-through; }\n.task-meta { font-size: .72rem; text-transform: capitalize; }\n.delete-button { border: 0; background: transparent; color: #8d9690; font-size: 1.25rem; }\n.delete-button:hover { color: #a64e3f; }\n.empty-state { padding: 20px; color: #77827c; text-align: center; }\nfooter { padding: 8px; font-size: .72rem; text-align: center; }\n@media (max-width: 700px) { .welcome { grid-template-columns: 1fr; } .task-form { grid-template-columns: 1fr 1fr; } .task-form label:first-child { grid-column: 1 / -1; } }\n@media (max-width: 480px) { .app-shell { padding: 16px; } .today-label { font-size: .72rem; } .task-form { grid-template-columns: 1fr; } .task-form label:first-child { grid-column: auto; } .task { flex-wrap: wrap; } .task-meta { width: calc(100% - 44px); margin-left: 29px; } }\n`
                : `body { margin: 0; font-family: system-ui, sans-serif; color: #162033; background: #f4f7fb; }\nmain { max-width: 760px; margin: 4rem auto; padding: 2rem; }\n.eyebrow { color: #4771c6; text-transform: uppercase; letter-spacing: .12em; }\nli { margin: .5rem 0; }\n` },
            { path: 'README.md', content: `# ${name}\n\n${description}\n\n## Roles\n\n${roles.map(role => `- ${role}`).join('\n')}\n\n## Features\n\n${features.map(feature => `- ${feature}`).join('\n')}\n\nDependencies are declared in package.json and are not installed automatically.\n` }
        ]
        : [{ path: 'README.md', content: `# ${name}\n\n${description}\n\n## Features\n\n${features.map(feature => `- ${feature}`).join('\n')}\n` }];
    const folders = template === 'react' ? ['src'] : [];
    return {
        name,
        template,
        openInVSCode,
        blueprint: {
            projectName: name,
            description,
            template,
            language,
            frontend: template === 'react' || template === 'html' ? template : 'none',
            backend: template === 'node' ? 'Node.js' : 'none',
            database: 'none (not requested)',
            features,
            roles,
            folders,
            files,
            dependencies,
            commands,
            testPlan,
            openInVSCode
        }
    };
}
