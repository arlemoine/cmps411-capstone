import { Amplify } from 'aws-amplify';

Amplify.configure({
  Auth: {
    Cognito: {
      userPoolId: import.meta.env.VITE_COGNITO_USER_POOL_ID || 'us-east-1_XBinEf5oU',
      userPoolClientId: import.meta.env.VITE_COGNITO_CLIENT_ID || '7g0gh4hagq65jmsd4pc3ka7bu6'
    }
  }
});
