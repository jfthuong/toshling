import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Type, Union

import requests
from statham.schema.constants import NotPassed
from statham.schema.elements import Object
from statham.schema.validation import format_checker

from . import _endpoints as endpoints


ArgType = Optional[Type[Object]]
RetType = Optional[Type[Object]]


@format_checker.register("date")
def is_date(value: str) -> bool:
    try:
        return bool(datetime.strptime(value, '%Y-%m-%d'))
    except ValueError:
        return False

@format_checker.register("time")
def is_time(value: str) -> bool:
    try:
        return bool(datetime.strptime(value, '%H:%M:%S'))
    except ValueError:
        return False


class StathamJSONEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Object):
            return {type(o).properties[k].source: v for k, v in o._dict.items() if not isinstance(v, NotPassed)}
        
        return json.JSONEncoder.default(self, o)


class Client:
    def __init__(self, api_key, api_endpoint_base='https://api2.toshl.com'):
        self.api_key = api_key
        self.api_endpoint_base = api_endpoint_base

        self.accounts = endpoints.Accounts(self)
        self.budgets = endpoints.Budgets(self)
        self.categories = endpoints.Categories(self)
        self.currencies = endpoints.Currencies(self)
        self.entries = endpoints.Entries(self)
        self.exports = endpoints.Exports(self)
        self.images = endpoints.Images(self)
        self.me = endpoints.Me(self)
        self.tags = endpoints.Tags(self)
    
    def request(self, href: str, method: str, argument_type: ArgType=None, return_type: RetType=None, **kwargs):
        # Prepare the request options (headers, data, parameters).
        options = self.__encode_request_options(method, argument_type, **kwargs)

        # Do the request.
        response = requests.request(method,
                                    self.api_endpoint_base + href.format(**kwargs),
                                    auth=(self.api_key, ''),
                                    **options)
        
        # Parse the response.
        return self.__parse_response(response, return_type)
    
    def iterate(self, href: str, argument_type: ArgType=None, return_type: RetType=None, **kwargs):
        ''' Makes a GET request, and handles pagination in the response headers.
        '''

        # Method is always GET.
        method = 'GET'

        # Prepare the request options (in particular request parameters).
        options = self.__encode_request_options(method, argument_type, **kwargs)

        # Create the initial URL.
        url = href.format(**kwargs)

        # While we have URLs to follow, keep yielding.
        while url:
            # Do the request.
            response = requests.request(method,
                                        self.api_endpoint_base + url,
                                        auth=(self.api_key, ''),
                                        **options)

            # Parse the response and yield the return value.
            yield self.__parse_response(response, return_type)

            # Check if we have another URL to follow.
            url = response.links.get('next', {}).get('url', None)
            
            # Clear parameters, as they're already encoded in the next url. If
            # we don't, they get duplicated.
            options['params'] = {}
    
    @staticmethod
    def __encode_request_options(method: str, argument_type: ArgType, **kwargs):
        options: Dict[str, Dict[str, Any]] = {}

        if argument_type:
            # Remap kwargs (which are modified to avoid Python reserved keywords) back into
            # the source keys of the argument object.
            remap = {}
            for k, v in kwargs.items():
                remap[argument_type.properties[k].source] = v

            # Construct the argument, which will validate all kwargs.
            argument = argument_type(remap)

            # If we GET, use the original remap, otherwise, JSON encode the argument.
            if method == 'GET':
                options['params'] = remap
            else:
                options['data'] = json.dumps(argument, cls=StathamJSONEncoder)
                options['headers'] = {'Content-Type': 'application/json'}
        
        return options
    
    @staticmethod
    def __parse_response(response: requests.Response, return_type: RetType) -> Union[None, Object, List[Object], Dict[str, Object]]:
        if response.ok:
            # Attempt to construct the return type, handling lists, and some
            # dicts especially (Toshl decided that on some endpoints such as
            # the currencies list that they'd actually return a dict).
            if return_type is None:
                return None
            plain = response.json()
            if isinstance(plain, list):
                return [return_type(p) for p in plain]
            elif set(plain.keys()).issubset({p.source for p in return_type.properties.values()}):
                return return_type(response.json())
            elif isinstance(plain, dict):
                return {k: return_type(v) for k, v in plain.items()}
            else:
                return plain
        else:
            response.raise_for_status()
