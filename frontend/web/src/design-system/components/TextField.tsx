import { useId, type ChangeEvent } from 'react';
import { AlertIcon } from './icons';
import { cx } from './cx';

export interface TextFieldProps {
  label: string;
  id?: string;
  name?: string;
  type?: string;
  value?: string;
  onChange?: (event: ChangeEvent<HTMLInputElement>) => void;
  placeholder?: string;
  /** Under the field; with error it also gets the alert mark. Never say whether an account exists. */
  helperText?: string;
  error?: boolean;
  required?: boolean;
  disabled?: boolean;
  readOnly?: boolean;
  autoComplete?: string;
  inputMode?: 'text' | 'email' | 'numeric' | 'tel' | 'search' | 'url' | 'none' | 'decimal';
  autoFocus?: boolean;
  className?: string;
}

export function TextField({ label, id, helperText, error, required, disabled, className, ...input }: TextFieldProps) {
  const autoId = useId();
  const fieldId = id ?? `ld-f-${autoId}`;
  const helpId = helperText ? `${fieldId}-help` : undefined;
  return (
    <div className={cx('ld-field', error && 'is-error', disabled && 'is-disabled', className)}>
      <label className="ld-field__label" htmlFor={fieldId}>
        {label}
        {required ? (
          <span className="ld-field__req" aria-hidden="true">
            *
          </span>
        ) : null}
      </label>
      <input
        id={fieldId}
        className="ld-field__input"
        type={input.type ?? 'text'}
        {...input}
        disabled={Boolean(disabled)}
        required={Boolean(required)}
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={helpId}
      />
      {helperText ? (
        <p className="ld-field__help" id={helpId}>
          {error ? (
            <span className="ld-field__help-icon">
              <AlertIcon size={16} />
            </span>
          ) : null}
          {helperText}
        </p>
      ) : null}
    </div>
  );
}
