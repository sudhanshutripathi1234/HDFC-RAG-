"use client";

import { FormEvent, useState } from "react";
import { motion } from "motion/react";
import { Button } from "@animate-ui/react/primitives/buttons/button";
import { TypingText, TypingTextCursor } from "@animate-ui/react/primitives/texts/typing";
import {
  ReducedMotionConfig,
  scale,
  useMotionTokens,
  useShouldReduceMotion,
} from "@animate-ui/react/utils/motion";

type ActiveQueryPromptProps = {
  value: string;
  onChange: (value: string) => void;
  onAsk: (question: string) => void;
};

function Icon({ name }: { name: string }) {
  return <span className="material-symbols-outlined">{name}</span>;
}

export function ActiveQueryPrompt({ value, onChange, onAsk }: ActiveQueryPromptProps) {
  const [focused, setFocused] = useState(false);
  const reduce = useShouldReduceMotion();
  const { spring } = useMotionTokens();
  const empty = !value.trim();
  const showTyping = empty && !focused && !reduce;

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    onAsk(value);
  }

  return (
    <ReducedMotionConfig>
      <div className="card composer-card">
        <div className="composer-meta">
          <label htmlFor="home-input">Active Query Prompt</label>
        </div>
        <motion.form
          className={`composer-field${focused ? " is-focused" : ""}`}
          onSubmit={onSubmit}
          animate={
            reduce
              ? { transform: "scale(1)", y: 0 }
              : focused
                ? { transform: "scale(1.012)", y: -2 }
                : { transform: "scale(1)", y: 0 }
          }
          transition={spring.pop}
        >
          <div className="composer-input-wrap">
            {showTyping ? (
              <span className="composer-placeholder" aria-hidden="true">
                <TypingText text="Drop your question here" loop holdDelay={1600} duration={55}>
                  <TypingTextCursor className="composer-cursor" />
                </TypingText>
              </span>
            ) : null}
            {empty && focused ? (
              <span className="composer-placeholder is-static" aria-hidden="true">
                Drop your question here
              </span>
            ) : null}
            <textarea
              id="home-input"
              rows={2}
              maxLength={500}
              placeholder=""
              aria-label="Drop your question here"
              value={value}
              onChange={(event) => onChange(event.target.value)}
              onFocus={() => setFocused(true)}
              onBlur={() => setFocused(false)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  onAsk(value);
                }
              }}
            />
          </div>
          <div className="composer-actions">
            <Button
              className="clear-btn"
              type="button"
              aria-label="Clear input"
              hidden={!value.trim()}
              hoverScale={1}
              tapScale={reduce ? 1 : scale.press}
              onClick={() => onChange("")}
            >
              <Icon name="close" />
            </Button>
            <Button
              className="send-btn"
              type="submit"
              aria-label="Ask"
              hoverScale={1}
              tapScale={reduce ? 1 : scale.press}
            >
              <Icon name="arrow_upward" />
            </Button>
          </div>
        </motion.form>
        <p className="tip">
          <Icon name="lightbulb" />
          <span>
            <strong>Tip:</strong> Ask one scheme + one fact (e.g. exit load of Small Cap).
          </span>
        </p>
      </div>
    </ReducedMotionConfig>
  );
}
