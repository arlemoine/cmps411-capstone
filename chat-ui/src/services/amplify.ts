import { Amplify } from 'aws-amplify';

Amplify.configure({
  Auth: {
    Cognito: {
      userPoolId: 'us-east-1_XBinEf5oU',
      userPoolClientId: '7g0gh4hagq65jmsd4pc3ka7bu6',
      region: 'us-east-1'
    }
  }
});