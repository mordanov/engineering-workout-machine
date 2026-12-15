export default function TopicFilters({ topics, topic, onTopic, days, onDays }) {
  return (
    <div className="filters">
      <label htmlFor="topic">Topic</label>
      <select id="topic" value={topic} onChange={(event) => onTopic(event.target.value)}>
        <option value="">All topics</option>
        {topics.map((name) => <option key={name} value={name}>{name}</option>)}
      </select>
      <label htmlFor="age">Fetched within</label>
      <select id="age" value={days} onChange={(event) => onDays(Number(event.target.value))}>
        <option value="0">Any time</option>
        <option value="1">Last 24 hours</option>
        <option value="7">Last 7 days</option>
        <option value="30">Last 30 days</option>
      </select>
    </div>
  );
}
