import "./Toggle.css"
import { useId } from "react";
/*
handleChange and isChecked are required, as those control the true/false nature of the variable, 
dataYes/No add clarifying text on the inside of the toggle, which will move when toggled to reveal the other choice.
dataYes/NoColor determines the text's color. anything the 'color' tag takes should work.
dataYes/NoBg works like the above, but deals with the toggle's background instead.
*/
export const Toggle = ({ handleChange, isChecked, id = useId(), dataYes = "", dataNo = "", dataYesColor = "var(--text)", dataNoColor = "var(--text)", dataYesBg = "var(--bg)", dataNoBg = "var(--bg)"}: {
    handleChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
    isChecked: boolean;
    id?: string;
    dataYes?: string;
    dataNo?: string;
    dataYesColor?: string;
    dataNoColor?: string;
    dataYesBg?: string;
    dataNoBg?: string;
}) => {
    return (
        <div className="toggle-container">
            <input
                type="checkbox"
                id={id}
                className="toggle"
                onChange={handleChange}
                checked={isChecked}
            />
            <label className="toggle-label" htmlFor={id}>
                <span
                    className="toggle-switch-inner"
                    data-yes={dataYes}
                    data-no={dataNo}
                    style={{
                        '--yes-color': dataYesColor,
                        '--no-color': dataNoColor,
                        '--yes-bg': dataYesBg,
                        '--no-bg': dataNoBg
                    } as React.CSSProperties}
                />
                <span className="toggle-switch"/>
            </label>
        </div>
    );
}