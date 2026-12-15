export default function PredictionPrompt({ prompt, value, onChange, disabled }) {
  return (
    <div>
      <label htmlFor="prediction">Your prediction</label>
      <p id="prompt">{prompt}</p>
      <textarea
        id="prediction"
        aria-describedby="prompt"
        rows={3}
        required
        disabled={disabled}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}
