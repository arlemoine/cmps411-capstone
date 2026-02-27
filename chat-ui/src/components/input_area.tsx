import { useState } from 'react'
import './input_area.css'

export interface InputAreaProps {
  message: string;
  onMessageChange: (value: string) => void;
  onSend: () => void;
  isLoading: boolean;
}

function InputArea({ message, onMessageChange, onSend, isLoading }: InputAreaProps) {
  const [preview, setPreview] = useState<string | ArrayBuffer | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);

  const handleFileChange = (e: React.FormEvent<HTMLInputElement>) => {
    const target = e.target as HTMLInputElement & {
      files: FileList;
    }

    const file = new FileReader;

    file.onload = function() {
      setPreview(file.result);
      setFileName(target.files[0].name);
    }
    file.readAsDataURL(target.files[0])
  }

  const handleKeyPress = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && !isLoading) {
      onSend();
    }
  }

  return (
    <>
      {preview && (
        <div className="preview">
          {fileName && <p><strong>{fileName}</strong></p>}
          <img src={preview as string} alt="Upload preview" />
        </div>
      )}
      <div className="input-area">
        <input
          type="text"
          value={message}
          onChange={(e) => onMessageChange(e.target.value)}
          onKeyPress={handleKeyPress}
          placeholder="Type a message..."
          disabled={isLoading}
        />
        <label className="upload-button" htmlFor="file">
          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
          >
            <path d="M 8.01,-0.57 C 5.23,1.94 3.37,4.66 3.37,4.66 l 2.23,0.01 c 0.43,-0.72 0.94,-1.46 1.42,-2.07 v 9.66 h 1.98 v -9.75 c 0.48,0.63 1.05,1.42 1.49,2.17 0.72,-0.01 1.44,-0.03 2.16,-0.04 0,0 -1.8,-2.64 -4.63,-5.2 z m -8.02,9.77 -0.17,1.24 L -1,16.57 h 9 9 l -0.82,-6.13 -0.17,-1.24 -2.49,0.34 0.17,1.24 0.44,3.3 H 8 1.86 l 0.44,-3.3 0.17,-1.24 z" />
          </svg>
        </label>
        <input
          id="file"
          type="file"
          name="image"
          onChange={handleFileChange}
        />
        <button className="send-button" onClick={onSend} disabled={isLoading}>
          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
          >
            <path d="M 0.18515966,0.15559092C 0.03723124,1.6238396 0.03194876,3.0991765 0,4.5719481 2.1177093,5.7387237 4.2256956,6.9248006 6.2283481,8.241469 4.2364609,9.4126034 2.1340547,10.414277 0.03032391,11.419161 0.07871121,12.947212 0.08793541,14.479196 0.28164484,16 1.9032331,15.336026 3.4569744,14.554017 5.0211827,13.793124 7.8194091,12.404756 10.589892,10.973639 13.324078,9.4896245 14.229095,8.9910691 15.123852,8.4777611 16,7.9407946 14.441233,6.9888325 12.798799,6.1501681 11.17278,5.2917481 8.1909344,3.7406241 5.170877,2.2442273 2.1094917,0.818093 1.4818176,0.53030664 0.84453016,0.25899074 0.20078107,0 0.19557407,0.0518636 0.19036677,0.10372728 0.18515966,0.15559092Z" />
          </svg>
        </button>
      </div>
    </>
  )
}

export default InputArea
