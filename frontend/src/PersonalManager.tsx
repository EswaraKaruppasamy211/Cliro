import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';

interface Task {
  id: string;
  title: string;
  description: string;
  status: 'pending' | 'completed';
  priority: 'low' | 'medium' | 'high';
  createdAt: string;
  dueDate?: string | null;
}

interface Reminder {
  id: string;
  title: string;
  description: string;
  remindAt: string;
  status: 'pending' | 'completed';
  notifiedAt?: string | null;
}

interface StudySession {
  id: string;
  subject: string;
  topic: string;
  plannedDate: string;
  startTime: string;
  durationMinutes: number;
  status: 'pending' | 'completed';
}

interface DailySummary {
  date: string;
  timezone: string;
  todayTasks: Task[];
  pendingTasks: Task[];
  completedTasks: Task[];
  overdueTasks: Task[];
  todayStudySessions: StudySession[];
  summary: {
    tasks: { total: number; pending: number; completed: number; overdue: number };
    progressPercent: number;
  };
}

const apiUrl = (path: string) => {
  const baseUrl = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
  return baseUrl ? `${baseUrl}${path}` : path;
};

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data && typeof data.error === 'string' ? data.error : `Request failed with HTTP ${response.status}.`);
  }
  return data as T;
}

export default function PersonalManager() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [sessions, setSessions] = useState<StudySession[]>([]);
  const [daily, setDaily] = useState<DailySummary | null>(null);
  const [notice, setNotice] = useState('');
  const [taskFilter, setTaskFilter] = useState<'all' | 'pending' | 'completed'>('all');
  const [priorityFilter, setPriorityFilter] = useState<'all' | 'low' | 'medium' | 'high'>('all');
  const [taskTitle, setTaskTitle] = useState('');
  const [taskDescription, setTaskDescription] = useState('');
  const [taskPriority, setTaskPriority] = useState<Task['priority']>('medium');
  const [taskDueDate, setTaskDueDate] = useState('');
  const [reminderTitle, setReminderTitle] = useState('');
  const [reminderDescription, setReminderDescription] = useState('');
  const [reminderAt, setReminderAt] = useState('');
  const [subject, setSubject] = useState('');
  const [topic, setTopic] = useState('');
  const [plannedDate, setPlannedDate] = useState('');
  const [startTime, setStartTime] = useState('');
  const [durationMinutes, setDurationMinutes] = useState(60);

  const refresh = useCallback(async () => {
    try {
      const statusQuery = new URLSearchParams();
      if (taskFilter !== 'all') statusQuery.set('status', taskFilter);
      if (priorityFilter !== 'all') statusQuery.set('priority', priorityFilter);
      const [taskData, reminderData, studyData, dailyData] = await Promise.all([
        requestJson<{ tasks: Task[] }>(apiUrl(`/api/manager/tasks?${statusQuery}`)),
        requestJson<{ reminders: Reminder[] }>(apiUrl('/api/manager/reminders')),
        requestJson<{ studySessions: StudySession[] }>(apiUrl('/api/manager/study')),
        requestJson<DailySummary>(apiUrl('/api/manager/daily'))
      ]);
      setTasks(taskData.tasks);
      setReminders(reminderData.reminders);
      setSessions(studyData.studySessions);
      setDaily(dailyData);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Personal Manager could not be loaded.');
    }
  }, [priorityFilter, taskFilter]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => {
      void requestJson<{ reminders: Reminder[]; newNotifications: number }>(apiUrl('/api/manager/reminders/due'))
        .then(result => {
          if (result.newNotifications > 0) {
            setNotice(`${result.newNotifications} reminder notification(s) are due.`);
            void refresh();
          }
        })
        .catch(() => undefined);
    }, 15_000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const createTask = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await requestJson<{ task: Task }>(apiUrl('/api/manager/tasks'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: taskTitle,
          description: taskDescription,
          priority: taskPriority,
          dueDate: taskDueDate || null
        })
      });
      setNotice('Task created.');
      setTaskTitle('');
      setTaskDescription('');
      setTaskDueDate('');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Task could not be created.');
    }
  };

  const updateTask = async (task: Task, changes: Partial<Task>) => {
    try {
      await requestJson<{ task: Task }>(apiUrl(`/api/manager/tasks/${encodeURIComponent(task.id)}`), {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(changes)
      });
      setNotice('Task updated.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Task could not be updated.');
    }
  };

  const deleteTask = async (taskId: string) => {
    if (!window.confirm('Delete this task?')) return;
    try {
      await requestJson(apiUrl(`/api/manager/tasks/${encodeURIComponent(taskId)}`), { method: 'DELETE' });
      setNotice('Task deleted.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Task could not be deleted.');
    }
  };

  const createReminder = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await requestJson<{ reminder: Reminder }>(apiUrl('/api/manager/reminders'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: reminderTitle, description: reminderDescription, remindAt: reminderAt })
      });
      setNotice('Reminder saved for local time while CLIRO is running.');
      setReminderTitle('');
      setReminderDescription('');
      setReminderAt('');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Reminder could not be created.');
    }
  };

  const deleteReminder = async (reminderId: string) => {
    if (!window.confirm('Delete this reminder?')) return;
    try {
      await requestJson(apiUrl(`/api/manager/reminders/${encodeURIComponent(reminderId)}`), { method: 'DELETE' });
      setNotice('Reminder deleted.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Reminder could not be deleted.');
    }
  };

  const completeReminder = async (reminder: Reminder) => {
    await updateReminder(reminder.id, reminder.status === 'completed' ? 'pending' : 'completed');
  };

  const updateReminder = async (reminderId: string, status: 'pending' | 'completed') => {
    try {
      await requestJson(apiUrl(`/api/manager/reminders/${encodeURIComponent(reminderId)}`), {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status })
      });
      setNotice('Reminder updated.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Reminder could not be updated.');
    }
  };

  const createStudySession = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await requestJson<{ studySession: StudySession }>(apiUrl('/api/manager/study'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ subject, topic, plannedDate, startTime, durationMinutes })
      });
      setNotice('Study session created.');
      setSubject('');
      setTopic('');
      setPlannedDate('');
      setStartTime('');
      setDurationMinutes(60);
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Study session could not be created.');
    }
  };

  const updateStudySession = async (session: StudySession) => {
    try {
      await requestJson(apiUrl(`/api/manager/study/${encodeURIComponent(session.id)}`), {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: session.status === 'completed' ? 'pending' : 'completed' })
      });
      setNotice('Study session updated.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Study session could not be updated.');
    }
  };

  const deleteStudySession = async (sessionId: string) => {
    if (!window.confirm('Delete this study session?')) return;
    try {
      await requestJson(apiUrl(`/api/manager/study/${encodeURIComponent(sessionId)}`), { method: 'DELETE' });
      setNotice('Study session deleted.');
      await refresh();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Study session could not be deleted.');
    }
  };

  return (
    <div className="personal-manager">
      {notice && <p className="manager-notice" role="status">{notice}</p>}
      {daily && (
        <section className="manager-summary">
          <article><span>TODAY</span><strong>{daily.todayTasks.length}</strong><small>tasks</small></article>
          <article><span>PENDING</span><strong>{daily.summary.tasks.pending}</strong><small>tasks</small></article>
          <article><span>OVERDUE</span><strong>{daily.overdueTasks.length}</strong><small>tasks</small></article>
          <article><span>PROGRESS</span><strong>{daily.summary.progressPercent}%</strong><small>completed</small></article>
        </section>
      )}

      <section className="manager-panel">
        <div className="manager-panel-head">
          <div><span className="eyebrow">TASKS</span><h3>Task dashboard</h3></div>
          <div className="manager-filters">
            <select value={taskFilter} onChange={event => setTaskFilter(event.target.value as typeof taskFilter)}>
              <option value="all">All status</option><option value="pending">Pending</option><option value="completed">Completed</option>
            </select>
            <select value={priorityFilter} onChange={event => setPriorityFilter(event.target.value as typeof priorityFilter)}>
              <option value="all">All priority</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option>
            </select>
          </div>
        </div>
        <form className="manager-form" onSubmit={createTask}>
          <label>Title<input value={taskTitle} maxLength={160} onChange={event => setTaskTitle(event.target.value)} /></label>
          <label>Description<textarea value={taskDescription} maxLength={4000} onChange={event => setTaskDescription(event.target.value)} /></label>
          <label>Priority<select value={taskPriority} onChange={event => setTaskPriority(event.target.value as Task['priority'])}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></label>
          <label>Due date<input type="datetime-local" value={taskDueDate} onChange={event => setTaskDueDate(event.target.value)} /></label>
          <button type="submit" className="workspace-action">CREATE TASK</button>
        </form>
        <div className="manager-list">
          {tasks.length === 0 ? <p className="workspace-empty">No tasks match this filter.</p> : tasks.map(task => (
            <article className="manager-record" key={task.id}>
              <div>
                <span>{task.priority.toUpperCase()} · {task.status.toUpperCase()}</span>
                <h4>{task.title}</h4>
                {task.description && <p>{task.description}</p>}
                {task.dueDate && <small>Due {new Date(task.dueDate).toLocaleString()}</small>}
              </div>
              <div className="manager-record-actions">
                <button type="button" onClick={() => void updateTask(task, { status: task.status === 'completed' ? 'pending' : 'completed' })}>{task.status === 'completed' ? 'REOPEN' : 'COMPLETE'}</button>
                <button type="button" onClick={() => void deleteTask(task.id)}>DELETE</button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="manager-panel">
        <div className="manager-panel-head"><div><span className="eyebrow">REMINDERS</span><h3>Local reminders</h3></div></div>
        <form className="manager-form" onSubmit={createReminder}>
          <label>Title<input value={reminderTitle} maxLength={160} onChange={event => setReminderTitle(event.target.value)} /></label>
          <label>Description<textarea value={reminderDescription} maxLength={4000} onChange={event => setReminderDescription(event.target.value)} /></label>
          <label>Reminder date and time<input type="datetime-local" value={reminderAt} onChange={event => setReminderAt(event.target.value)} /></label>
          <button type="submit" className="workspace-action">CREATE REMINDER</button>
        </form>
        <p className="manager-limit">Detected in-app while CLIRO is running. Closed-app OS reminders are not claimed.</p>
        <div className="manager-list">
          {reminders.length === 0 ? <p className="workspace-empty">No reminders scheduled.</p> : reminders.map(reminder => (
            <article className="manager-record" key={reminder.id}>
              <div><span>{reminder.status.toUpperCase()}{reminder.notifiedAt ? ' · NOTIFIED' : ''}</span><h4>{reminder.title}</h4>{reminder.description && <p>{reminder.description}</p>}<small>{new Date(reminder.remindAt).toLocaleString()}</small></div>
              <div className="manager-record-actions">
                <button type="button" onClick={() => void completeReminder(reminder)}>{reminder.status === 'completed' ? 'REOPEN' : 'COMPLETE'}</button>
                <button type="button" onClick={() => void deleteReminder(reminder.id)}>DELETE</button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="manager-panel">
        <div className="manager-panel-head"><div><span className="eyebrow">STUDY</span><h3>Study sessions</h3></div></div>
        <form className="manager-form" onSubmit={createStudySession}>
          <label>Subject<input value={subject} maxLength={120} onChange={event => setSubject(event.target.value)} /></label>
          <label>Topic<input value={topic} maxLength={400} onChange={event => setTopic(event.target.value)} /></label>
          <label>Date<input type="date" value={plannedDate} onChange={event => setPlannedDate(event.target.value)} /></label>
          <label>Start time<input type="time" value={startTime} onChange={event => setStartTime(event.target.value)} /></label>
          <label>Duration (minutes)<input type="number" min="1" max="1440" value={durationMinutes} onChange={event => setDurationMinutes(Number(event.target.value))} /></label>
          <button type="submit" className="workspace-action">ADD SESSION</button>
        </form>
        <div className="manager-list">
          {sessions.length === 0 ? <p className="workspace-empty">No study sessions planned.</p> : sessions.map(session => (
            <article className="manager-record" key={session.id}>
              <div><span>{session.status.toUpperCase()}</span><h4>{session.subject}: {session.topic}</h4><small>{session.plannedDate} · {session.startTime} · {session.durationMinutes} min</small></div>
              <div className="manager-record-actions">
                <button type="button" onClick={() => void updateStudySession(session)}>{session.status === 'completed' ? 'REOPEN' : 'COMPLETE'}</button>
                <button type="button" onClick={() => void deleteStudySession(session.id)}>DELETE</button>
              </div>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
