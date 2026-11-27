(() => {
  const root = document.getElementById('kanban-root');
  const dataNode = document.getElementById('pp-board-data');
  if (!root || !dataNode) return;

  const initial = JSON.parse(dataNode.textContent);
  const columns = [
    ['todo', 'To Do'],
    ['in_progress', 'In Progress'],
    ['review', 'Review'],
    ['completed', 'Completed'],
  ];

  if (!window.React || !window.ReactDOM || !window.ProjectPilot) return;
  document.getElementById('kanban-fallback')?.setAttribute('hidden', '');

  const { useState, useEffect, useCallback } = React;
  const h = React.createElement;

  const priorityClass = (priority) => `priority-strip priority-${priority || 'medium'}`;

  const Card = ({ task, index, canEdit }) => h(
    'article',
    {
      className: 'task-card',
      draggable: canEdit,
      'data-index': index,
      onDragStart: (event) => {
        event.dataTransfer.setData('text/plain', String(task.id));
        event.dataTransfer.effectAllowed = 'move';
        event.currentTarget.classList.add('dragging');
      },
      onDragEnd: (event) => event.currentTarget.classList.remove('dragging'),
    },
    h('div', { className: priorityClass(task.priority) }),
    h('h4', null, task.title),
    task.description ? h('p', null, task.description) : null,
    h('div', { className: 'card-meta' },
      h('span', null, task.assignee_name),
      h('span', { className: task.is_overdue ? 'badge red' : 'badge gray' },
        task.due_date || 'No due date'
      )
    ),
    h('div', { className: 'card-meta', style: { marginTop: '8px' } },
      h('span', null, `${task.comment_count} comments`),
      h('span', null, `${task.actual_hours}h logged`),
      h('a', { className: 'btn btn-sm btn-ghost', href: `/tasks/${task.id}/` }, 'Open')
    )
  );

  const Column = ({ column, tasks, canEdit, onDropTask }) => {
    const [over, setOver] = useState(false);
    return h(
      'section',
      {
        className: `kanban-column${over ? ' drag-over' : ''}`,
        onDragOver: (event) => { event.preventDefault(); setOver(true); },
        onDragLeave: () => setOver(false),
        onDrop: (event) => {
          event.preventDefault();
          setOver(false);
          const id = Number(event.dataTransfer.getData('text/plain'));
          const card = event.target.closest?.('.task-card');
          const index = card ? Number(card.dataset.index || tasks.length) : tasks.length;
          if (id) onDropTask(id, column[0], index);
        },
      },
      h('div', { className: 'column-head' },
        h('h3', null, column[1]),
        h('span', { className: 'count' }, String(tasks.length).padStart(2, '0'))
      ),
      tasks.length
        ? tasks.map((task, index) => h(Card, { key: task.id, task, index, canEdit }))
        : h('div', { className: 'empty small' }, 'Drop a task here'),
    );
  };

  const Board = () => {
    const [board, setBoard] = useState(initial.board);
    const [busy, setBusy] = useState(false);
    const [note, setNote] = useState('Live board connected');

    useEffect(() => {
      const socket = window.ProjectPilot.connect(initial.ws, {
        'board.update': (payload) => setBoard(payload.board),
        'presence.update': (payload) => setNote(`${payload.user}: ${payload.status}`),
      });
      const sendPresence = () => {
        if (socket?.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ action: 'presence', status: 'viewing board' }));
        }
      };
      socket?.addEventListener('open', sendPresence);
      return () => socket?.close();
    }, []);

    const dropTask = useCallback(async (taskId, status, position) => {
      setBusy(true);
      try {
        await window.ProjectPilot.api(`/api/tasks/${taskId}/move/`, {
          method: 'POST',
          body: JSON.stringify({ status, position }),
        });
        window.ProjectPilot.toast('Board updated', `Task moved to ${status.replace('_', ' ')}.`);
      } catch (error) {
        window.ProjectPilot.toast('Move failed', error.message);
        const snapshot = await window.ProjectPilot.api(`/api/board/projects/${initial.projectId}/`);
        setBoard(snapshot.board);
      } finally {
        setBusy(false);
      }
    }, []);

    return h('div', null,
      h('div', { className: 'spread', style: { marginBottom: '12px' } },
        h('span', { className: 'presence-note' }, busy ? 'Saving move…' : note),
        h('a', { className: 'btn btn-sm', href: `/projects/${initial.projectId}/tasks/new/` }, '+ New task')
      ),
      h('div', { className: 'kanban-wrap' },
        columns.map((column) => h(Column, {
          key: column[0],
          column,
          tasks: board?.[column[0]] || [],
          canEdit: initial.canEdit,
          onDropTask: dropTask,
        }))
      )
    );
  };

  ReactDOM.createRoot(root).render(h(Board));
})();
